"""Opt-in OpenAI-compatible backend and restricted synthetic-project execution."""

import ast
import hashlib
import json
import os
import subprocess
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
import run_delivery_ablation
from delivery_cases import implementation

from specharness import independent_agent, native_chat
from specharness.config import validate

MAX_CALLS = 16
MAX_OUTPUT = 4096
SAFE_TOOLS = {"read_file", "glob", "edit"}
INSTRUCTIONS = (
    " This is a restricted synthetic Python task. Only read subject.py and test_smoke.py. "
    "Edit subject.py only. Keep exactly def apply(value): with one simple return expression. "
    "No imports, statements, comments, loops, comprehensions, delegation or test execution."
)
CHECKS = (
    " For this experiment every source must be exactly two lines: from subject import apply "
    "and self.assertEqual(apply(INPUT), EXPECTED). Use only small Python literals. "
    "Represent each scenario in a separate test."
)


def child_environment():
    # Neither generated programs nor the independent checks need provider secrets.
    keep = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}
    return {k: v for k, v in os.environ.items() if k.upper() in keep} | {"PYTHONNOUSERSITE": "1"}


def require(ok):
    if not ok:
        raise ValueError("Outside the restricted synthetic study grammar")


def _literal(node):
    value = ast.literal_eval(node)
    atoms = value if isinstance(value, (list, tuple)) else [value]
    require(len(atoms) <= 32)
    for atom in atoms:
        require(
            atom is None
            or type(atom) is bool
            or type(atom) is int
            and abs(atom) <= 1_000_000
            or type(atom) is str
            and len(atom) <= 128
        )


def check_test(source):
    """Validate raw bodies before IndependentSuite embeds them in its module."""
    require(len(source) <= 1024 and len(source.splitlines()) == 2)
    require(source.splitlines()[0] == "from subject import apply")
    head, expr = ast.parse(source).body
    require(isinstance(head, ast.ImportFrom) and isinstance(expr, ast.Expr))
    call = expr.value
    require(
        isinstance(call, ast.Call)
        and not call.keywords
        and ast.unparse(call.func) == "self.assertEqual"
        and len(call.args) == 2
    )
    actual, expected = call.args
    require(
        isinstance(actual, ast.Call)
        and not actual.keywords
        and isinstance(actual.func, ast.Name)
        and actual.func.id == "apply"
        and len(actual.args) == 1
    )
    _literal(actual.args[0])
    _literal(expected)


def check_subject(source, *, max_multiplier=100):
    """Only first-order operations on small, plain literals supplied by the study."""
    require(len(source) <= 1024 and source.startswith("def apply(value):"))
    if "#" in source:
        # A literal hash is valid data in some fixtures. Comments are still disallowed.
        import io
        import tokenize

        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        require(all(token.type != tokenize.COMMENT for token in tokens))
    module = ast.parse(source.encode("utf-8"))
    require(len(module.body) == 1)
    fn = module.body[0]
    require(
        isinstance(fn, ast.FunctionDef) and len(fn.body) == 1 and isinstance(fn.body[0], ast.Return)
    )
    value = fn.body[0].value
    require(value is not None and len(list(ast.walk(value))) <= 60)

    def visit(node):
        if isinstance(node, ast.Name):
            require(node.id == "value")
        elif isinstance(node, ast.Call):
            require(not node.keywords and len(node.args) <= 3)
            if isinstance(node.func, ast.Name):
                require(
                    node.func.id
                    in {
                        "abs",
                        "min",
                        "max",
                        "len",
                        "bool",
                        "int",
                        "sorted",
                        "list",
                        "set",
                        "tuple",
                        "round",
                        "sum",
                        "reversed",
                    }
                )
            else:
                require(
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr
                    in {
                        "lower",
                        "upper",
                        "casefold",
                        "strip",
                        "lstrip",
                        "rstrip",
                        "removeprefix",
                        "removesuffix",
                        "startswith",
                        "endswith",
                        "split",
                        "rsplit",
                        "partition",
                        "rpartition",
                        "count",
                    }
                )
                visit(node.func.value)
            for arg in node.args:
                visit(arg)
        elif isinstance(node, ast.Subscript):
            visit(node.value)
            visit(node.slice)
        elif isinstance(node, ast.Slice):
            for child in ast.iter_child_nodes(node):
                _literal(child)
        elif isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Mult):
                require(
                    isinstance(node.right, ast.Constant)
                    and type(node.right.value) is int
                    and abs(node.right.value) <= max_multiplier
                    and sum(isinstance(n, ast.Mult) for n in ast.walk(value)) <= 1
                )
            else:
                require(isinstance(node.op, (ast.Add, ast.Sub, ast.FloorDiv, ast.Div)))
            visit(node.left)
            visit(node.right)
        elif isinstance(node, (ast.Compare, ast.IfExp, ast.UnaryOp, ast.BoolOp)):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.expr):
                    visit(child)
        else:
            _literal(node)

    visit(value)


class Live:
    max_calls = MAX_CALLS
    editable = frozenset({"subject.py"})
    instructions = INSTRUCTIONS
    checks = CHECKS
    max_multiplier = 100

    @property
    def readable(self):
        return self.editable | {"test_smoke.py", "subject.py"}

    def validate_edit(self, source):
        check_subject(source, max_multiplier=self.max_multiplier)

    def __init__(self, path, limit):
        try:
            self.limit = Decimal(str(limit))
        except InvalidOperation:
            raise ValueError("Invalid USD budget") from None
        if not self.limit.is_finite() or not 0 < self.limit <= 30:
            raise ValueError("Budget must be in (0, 30] USD")
        self.config = validate(json.loads(path.read_text(encoding="utf-8")))
        self.prices, models = {}, {}
        for role in ("weak", "strong"):
            endpoint = self.config[role]
            url = urlsplit(endpoint["base_url"])
            if url.scheme != "https" and url.hostname not in ("127.0.0.1", "::1", "localhost"):
                raise ValueError("Use HTTPS for remote providers")
            if endpoint["key_env"] and not os.environ.get(endpoint["key_env"]):
                raise ValueError("Missing configured provider credential")
            self.prices[role] = {k: endpoint[f"{k}_price"] for k in ("input", "output")}
            if not all(self.prices[role].values()):
                raise ValueError("Positive input and output prices required for both roles")
            models[role] = hashlib.sha256(endpoint["model"].encode()).hexdigest()
        self.options = dict(
            model_sha256=models,
            limit_usd=str(self.limit),
            max_calls=self.max_calls,
            max_output=MAX_OUTPUT,
        )
        self.spent = Decimal(0)
        self.stop = None

    def begin(self, identity):
        self.identity = identity
        self.calls = self.blocked = 0

    def _log(self, role, event, **values):
        with self.ledger.open("a", encoding="utf-8", newline="\n") as f:
            entry = dict(self.identity, role=role, event=event, **values)
            f.write(json.dumps(entry, allow_nan=False) + "\n")

    def _fail(self, reason):
        self.stop = reason
        raise ValueError("Study halted")

    def __call__(self, role, request):
        if self.stop or self.calls >= self.max_calls:
            self._fail(self.stop or "call_limit")
        endpoint = self.config[role]
        request.update(model=endpoint["model"], stream=False)
        request.pop("max_tokens", None)
        request["max_completion_tokens"] = min(
            MAX_OUTPUT, request.get("max_completion_tokens", MAX_OUTPUT)
        )
        schema = request.get("response_format", {}).get("json_schema", {}).get("name")
        if (
            schema in ("independent_tests", "delivery_challenge")
            or request.get("tools")
            and not schema
        ):
            first, *rest = request["messages"]
            hint = self.checks if schema else self.instructions
            request["messages"] = [{**first, "content": first["content"] + hint}, *rest]
        body = json.dumps(request, ensure_ascii=False, allow_nan=False).encode()
        prices = self.prices[role]

        def cost(i, o):
            return (Decimal(str(prices["input"])) * i + Decimal(str(prices["output"])) * o) / 10**6

        # Bound output in the request, reserve twice the serialized input bytes and
        # a framing allowance. Stop on an unpriced or unexpectedly large receipt.
        input_bound = len(body) * 2 + 2048
        output_bound = request["max_completion_tokens"]
        reserve = cost(input_bound, output_bound)
        if self.spent + reserve > self.limit:
            self._fail("budget")
        self._log(role, "reserved", usd=str(reserve))
        self.calls += 1
        headers = {"Content-Type": "application/json"}
        if key := endpoint["key_env"]:
            headers["Authorization"] = "Bearer " + os.environ[key]
        try:
            response = httpx.post(
                endpoint["base_url"].rstrip("/") + "/chat/completions",
                content=body,
                headers=headers,
                follow_redirects=False,
                trust_env=False,
                timeout=45,
            )
            response.raise_for_status()
            result = response.json()
            usage = result["usage"]
            i, o = usage["prompt_tokens"], usage["completion_tokens"]
            require(type(i) is int and i > 0 and type(o) is int and o >= 0)
        except Exception:
            self._fail("unsettled")
        actual = cost(i, o)
        self._log(role, "settled", usd=str(actual), input_tokens=i, output_tokens=o)
        self.spent += actual
        if i > input_bound or o > output_bound or actual > reserve:
            self._fail("receipt_overrun")
        return result

    def verify_subject(self, text, initial):
        if text != implementation(initial):
            check_subject(text)

    def grade(self, root, project, examples):
        runner = SimpleNamespace(run=partial(subprocess.run, env=child_environment()))
        with patch.object(run_delivery_ablation, "subprocess", runner):
            return run_delivery_ablation._grade(root, project, examples)

    @contextmanager
    def guard(self, project):
        original = native_chat.execute
        validate_body = independent_agent._validate_body

        def guarded_body(source):
            try:
                check_test(source)
                validate_body(source)
            except Exception:
                self.blocked += 1
                raise ValueError("Unsupported test") from None

        def execute(name, args, root, *other, **kwargs):
            try:
                require(root == project.resolve() and name in SAFE_TOOLS)
                if name == "edit":
                    require(args["path"] in self.editable)
                    current = (project / args["path"]).read_text(encoding="utf-8")
                    old, new = [args[k].replace("\r\n", "\n") for k in ("oldString", "newString")]
                    require(old and current.count(old) == 1 and "\r" not in new)
                    self.validate_edit(current.replace(old, new, 1))
                if name == "read_file":
                    require(args["path"] in self.readable)
            except Exception:
                self.blocked += 1
                raise ValueError("Use the restricted study grammar") from None
            return original(name, args, root, *other, **kwargs)

        tools = [t for t in native_chat.TOOLS if t["function"]["name"] in SAFE_TOOLS]
        with (
            patch.object(native_chat, "execute", execute),
            patch.object(native_chat, "external_environment", child_environment),
            patch.object(native_chat, "TOOLS", tools),
            patch.object(independent_agent, "_validate_body", guarded_body),
        ):
            yield
