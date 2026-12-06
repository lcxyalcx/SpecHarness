"""Attach the production workspace check hook to an isolated OpenCode trial."""

import json
import re
import shutil
import sys

from visible_checks import source

from specharness.workspace_checks import WorkspaceChecks

PUBLIC_PATH = "tests/test_specharness_visible.py"
PUBLIC_NOTE = (
    "Public executable checks for this task are in " + PUBLIC_PATH + ". "
    "The host runs syntax checks, imports, and these public checks after source edits. "
    "It can apply a bounded local repair and will report the result. Re-read repaired "
    "source before further edits. Leave the public checks unchanged."
)


class TrialChecks:
    def __init__(self, endpoint, case_id):
        self.endpoint = endpoint
        self.case_id = case_id
        self.workspace = None

    def prepare(self, project, trial, case):
        self.project, self.trial = project, trial
        public = trial / "public-specification" / "visible.py"
        public.parent.mkdir()
        public.write_bytes(source(self.case_id).encode("utf-8"))
        shutil.copyfile(public, project / PUBLIC_PATH)
        modules = sorted(set(re.findall(r"src/[a-z_]+/[a-z_]+\.py\b", case["prompt"])))
        if not modules or not all((project / name).is_file() for name in modules):
            raise ValueError("The fixed task prompt must name the source module")
        self.workspace = WorkspaceChecks(
            project,
            ["src"],
            {
                "trusted": True,
                "task": case["prompt"],
                "python": sys.executable,
                "import_roots": ["src"],
                "public_scripts": [str(public)],
                "check_paths": modules,
                "max_repairs": 2,
                "timeout_s": 20,
                "include_diff": True,
            },
            on_event=self.record,
            repair_limit=4,
        )
        return PUBLIC_NOTE

    def record(self, step, stage, result):
        if stage == "after_patch" and result["status"] == "repaired":
            target = self.trial / "patches" / str(step) / "after" / "src"
            shutil.copytree(self.project / "src", target)
        self.endpoint.study.append(
            "postchecks.jsonl",
            {
                "session_id": self.endpoint.sid,
                "case": self.case_id,
                "step": step,
                "stage": stage,
                **result,
            },
        )

    def complete(self, step, role, request):
        target = self.trial / "patches" / str(step) / "before" / "src"
        if not target.exists():
            shutil.copytree(self.project / "src", target)
        study, sid = self.endpoint.study, self.endpoint.sid
        response = study.complete(sid, step, role, request, phase="postcheck_repair")
        study.append(
            "repair-actions.jsonl",
            {
                "session_id": sid,
                "step": step,
                "role": role,
                "id": response.get("id"),
                "evidence": json.loads(request["messages"][-1]["content"]),
                "response": response["choices"][0]["message"].get("content"),
            },
        )
        return response

    def finish(self):
        # Drain any in-flight HTTP step, then freeze the workspace for external grading.
        with self.endpoint.lock:
            self.endpoint.closed = True
            return self.workspace.finish()
