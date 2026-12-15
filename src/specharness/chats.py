"""Local conversation history, turn ownership and one-use tool approvals."""

import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .opencode import executable


class ChatError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Turn:
    def __init__(self, policy):
        self.policy = policy
        self.stopped = threading.Event()
        self.condition = threading.Condition()
        self.pending = None
        self.asked_at = None
        self.answer = None


class Chats:
    def __init__(self, directory, app):
        self.directory = directory
        self.app = app
        self.lock = threading.RLock()
        self.active = {}
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, project TEXT NOT NULL,
                    runtime TEXT NOT NULL, status TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, chat TEXT NOT NULL,
                    kind TEXT NOT NULL, text TEXT NOT NULL,
                    permission TEXT, decision TEXT, request TEXT, UNIQUE(chat, request)
                );
                CREATE INDEX IF NOT EXISTS chat_events ON events(chat, id);
            """)
            # A NULL policy marks chats created before intervention tracking.
            db.execute("BEGIN IMMEDIATE")
            if "policy" not in {r["name"] for r in db.execute("PRAGMA table_info(chats)")}:
                db.execute("ALTER TABLE chats ADD COLUMN policy TEXT")
            columns = {r["name"] for r in db.execute("PRAGMA table_info(events)")}
            if "intervention" not in columns:
                db.execute("ALTER TABLE events ADD COLUMN intervention TEXT")
            if "confirmation_ms" not in columns:
                db.execute("ALTER TABLE events ADD COLUMN confirmation_ms INTEGER")
            db.execute("""INSERT INTO events(chat,kind,text)
                          SELECT id,'status','服务已重新启动，上次回复已结束。'
                          FROM chats WHERE status != 'idle'""")
            db.execute(
                "UPDATE events SET decision='denied' "
                "WHERE permission IS NOT NULL AND decision IS NULL"
            )
            db.execute("UPDATE chats SET status='idle' WHERE status!='idle'")

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.directory / "chats.sqlite3", timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def create(self, project, policy="balanced"):
        if policy not in ("quality", "balanced", "cost"):
            raise ChatError(400, "请选择质量优先、均衡或成本优先。")
        if not isinstance(project, str):
            raise ChatError(400, "项目路径应为文本。")
        project = project.strip()
        if project:
            try:
                folder = Path(project).expanduser()
                if folder.is_absolute():
                    folder = folder.resolve(strict=True)
            except (OSError, RuntimeError) as exc:
                raise ChatError(400, "无法读取项目目录，请检查路径和访问权限。") from exc
            if not folder.is_absolute() or not folder.is_dir():
                raise ChatError(400, "请输入本机上已存在的项目绝对路径。")
            project = str(folder)
        sid = "sh_" + uuid4().hex
        runtime = "agent" if project and executable() else "builtin"
        with self.db() as db:
            db.execute(
                "INSERT INTO chats(id,title,project,runtime,status,updated_at,policy) "
                "VALUES (?,?,?,?,?,?,?)",
                (sid, "新对话", project, runtime, "idle", now(), policy),
            )
        return self.detail(sid)

    def policy(self, sid):
        # Both the native tool loop and OpenCode's gateway use the same chat ID.
        with self.lock:
            turn = self.active.get(sid)
            if turn:
                return turn.policy
        with self.db() as db:
            row = db.execute("SELECT policy FROM chats WHERE id=?", (sid,)).fetchone()
        return (row and row["policy"]) or "balanced"

    def list(self):
        with self.db() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,title,project,status,updated_at,COALESCE(policy,'balanced') policy, "
                    "(SELECT kind FROM events WHERE chat=chats.id "
                    "ORDER BY id DESC LIMIT 1) AS last_kind FROM chats "
                    "ORDER BY updated_at DESC,id"
                )
            ]

    def detail(self, sid):
        with self.db() as db:
            db.execute("BEGIN")
            chat = db.execute(
                "SELECT id,title,project,status,updated_at,policy FROM chats WHERE id=?", (sid,)
            ).fetchone()
            if not chat:
                raise ChatError(404, "对话不存在。")
            events = []
            tracked = chat["policy"] is not None
            counts = {"allowed": 0, "denied": 0, "interrupted": 0}
            confirmation_ms = 0
            for row in db.execute(
                "SELECT id,kind,text,permission,decision,intervention,confirmation_ms "
                "FROM events WHERE chat=? ORDER BY id",
                (sid,),
            ):
                event = {k: row[k] for k in ("id", "kind", "text")}
                if row["decision"]:
                    event["decision"] = row["decision"]
                elif row["permission"]:
                    event["permission_id"] = row["permission"]
                if action := row["intervention"]:
                    counts[action] += 1
                    event["intervention"] = action
                    if row["confirmation_ms"] is not None:
                        event["confirmation_ms"] = row["confirmation_ms"]
                        confirmation_ms += row["confirmation_ms"]
                events.append(event)
        interventions = None
        if tracked or any(counts.values()):
            interventions = {
                **counts,
                "complete": tracked,
                "confirmation_ms": confirmation_ms
                if counts["allowed"] + counts["denied"]
                else None,
            }
        return {
            **dict(chat),
            "policy": chat["policy"] or "balanced",
            "interventions": interventions,
            "events": events,
            "recent_routes": self.app.stores["live"].recent_routes(sid),
        }

    def send(self, sid, text, request_id, port):
        if not isinstance(text, str) or not text.strip() or len(text) > 12000 or "\0" in text:
            raise ChatError(400, "请输入 1 至 12000 字符的消息。")
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
            raise ChatError(400, "缺少有效的消息标识。")
        with self.lock:
            with self.db() as db:
                row = db.execute(
                    "SELECT project,runtime,policy FROM chats WHERE id=?", (sid,)
                ).fetchone()
                if row is None:
                    raise ChatError(404, "对话不存在。")
                previous = db.execute(
                    "SELECT text FROM events WHERE chat=? AND request=?", (sid, request_id)
                ).fetchone()
                if previous:
                    if previous["text"] != text:
                        raise ChatError(409, "消息标识已被其他内容使用。")
                    return self.detail(sid)
                if sid in self.active:
                    raise ChatError(409, "请等待当前回复结束。")
                first = not db.execute(
                    "SELECT 1 FROM events WHERE chat=? LIMIT 1", (sid,)
                ).fetchone()
                db.execute(
                    "INSERT INTO events(chat,kind,text,request) VALUES (?,'user',?,?)",
                    (sid, text, request_id),
                )
                db.execute(
                    "UPDATE chats SET status='running',updated_at=? WHERE id=?", (now(), sid)
                )
                if first:
                    db.execute(
                        "UPDATE chats SET title=? WHERE id=?", (" ".join(text.split())[:55], sid)
                    )
            turn = Turn(row["policy"] or "balanced")
            self.app.stores["live"].register_session(sid)
            self.active[sid] = turn
            threading.Thread(
                target=self._work,
                args=(sid, row["project"], row["runtime"], text, port, turn),
                daemon=True,
            ).start()
        return self.detail(sid)

    def _append(self, sid, kind, text):
        if not text:
            return
        with self.db() as db:
            prev = db.execute(
                "SELECT kind,id FROM events WHERE chat=? ORDER BY id DESC LIMIT 1", (sid,)
            ).fetchone()
            if kind == "assistant" and prev and prev["kind"] == kind:
                db.execute("UPDATE events SET text=text||? WHERE id=?", (text, prev["id"]))
            else:
                db.execute("INSERT INTO events(chat,kind,text) VALUES (?,?,?)", (sid, kind, text))
            db.execute("UPDATE chats SET updated_at=? WHERE id=?", (now(), sid))

    def _ask(self, sid, turn, description):
        with turn.condition:
            if turn.stopped.is_set():
                return False
            pid = uuid4().hex
            turn.pending, turn.answer = pid, None
            with self.db() as db:
                db.execute(
                    "UPDATE chats SET status='waiting',updated_at=? WHERE id=?", (now(), sid)
                )
                db.execute(
                    "INSERT INTO events(chat,kind,text,permission) VALUES (?,'permission',?,?)",
                    (sid, description, pid),
                )
            turn.asked_at = time.monotonic()
            turn.condition.wait_for(lambda: turn.answer is not None or turn.stopped.is_set())
            turn.pending = None
            return turn.answer is True and not turn.stopped.is_set()

    def answer(self, sid, pid, allow):
        if type(allow) is not bool:
            raise ChatError(400, "请选择允许或拒绝。")
        with self.lock:
            turn = self.active.get(sid)
            if turn:
                with turn.condition:
                    if (
                        pid
                        and turn.pending == pid
                        and turn.answer is None
                        and not turn.stopped.is_set()
                    ):
                        elapsed = round((time.monotonic() - turn.asked_at) * 1000)
                        action = "allowed" if allow else "denied"
                        with self.db() as db:
                            db.execute(
                                "UPDATE events SET decision=?, intervention=?, confirmation_ms=? "
                                "WHERE chat=? AND permission=?",
                                (action, action, elapsed, sid, pid),
                            )
                            db.execute(
                                "UPDATE chats SET status='running',updated_at=? WHERE id=?",
                                (now(), sid),
                            )
                        turn.answer = allow
                        turn.condition.notify_all()
                        return
        raise ChatError(409, "此操作已处理或过期。")

    def stop(self, sid):
        with self.lock:
            turn = self.active.get(sid)
            if turn:
                with turn.condition:
                    if turn.stopped.is_set():
                        return
                    with self.db() as db:
                        # Revoking an outstanding permission is not a user denial.
                        db.execute(
                            "UPDATE events SET decision='denied' "
                            "WHERE chat=? AND permission=? AND decision IS NULL",
                            (sid, turn.pending),
                        )
                        db.execute(
                            "INSERT INTO events(chat,kind,text,intervention) "
                            "VALUES (?,'status','已停止回复。','interrupted')",
                            (sid,),
                        )
                        db.execute(
                            "UPDATE chats SET status='running',updated_at=? WHERE id=?",
                            (now(), sid),
                        )
                    turn.stopped.set()
                    turn.condition.notify_all()
            else:
                self.detail(sid)

    def _work(self, sid, project, runtime, prompt, port, turn):
        def emit(kind, text):
            with turn.condition:
                if not turn.stopped.is_set():
                    self._append(sid, "assistant" if kind == "text" else kind, str(text))

        def ask(description):
            return self._ask(sid, turn, description)

        try:
            if runtime == "agent":
                from .chat_runtime import RuntimeUnavailable, run_turn

                try:
                    run_turn(
                        project,
                        sid,
                        prompt,
                        port,
                        self.app.settings.read(),
                        emit,
                        ask,
                        turn.stopped,
                        state_dir=self.directory / "chat-runtime",
                    )
                    return
                except RuntimeUnavailable:
                    # No prompt was dispatched. Continue with the packaged project tools.
                    with self.db() as db:
                        db.execute("UPDATE chats SET runtime='builtin' WHERE id=?", (sid,))
            from .native_chat import run_turn as native_turn

            native_turn(
                self.app, self.detail(sid), emit, ask, turn.stopped, incomplete_kind="error"
            )
        except Exception as exc:
            # Provider errors entering through the gateway have already been sanitized.
            message = (
                str(exc)
                if isinstance(exc, (ValueError, RuntimeError)) or hasattr(exc, "status")
                else "对话暂时无法继续，请重试。"
            )
            emit("error", message[:1500])
        finally:
            with self.lock:
                with self.db() as db:
                    db.execute(
                        "UPDATE chats SET status='idle',updated_at=? WHERE id=?", (now(), sid)
                    )
                self.active.pop(sid, None)
