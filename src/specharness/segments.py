"""Addressable portions of a single assistant message and their validation."""

import copy
import json
import re
from collections import defaultdict
from dataclasses import dataclass

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from referencing import Registry
from referencing.exceptions import Unresolvable


class InvalidStep(ValueError):
    """The proposed message or repair cannot be safely interpreted."""


def json_value(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InvalidStep("duplicate JSON property")
            result[key] = value
        return result

    def invalid_constant(_):
        raise InvalidStep("non-finite JSON value")

    if not isinstance(raw, str):
        raise InvalidStep("expected JSON text")
    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise InvalidStep("invalid JSON value") from exc


def json_object(raw):
    value = json_value(raw)
    if not isinstance(value, dict):
        raise InvalidStep("expected a JSON object")
    return value


def matches_schema(value, schema):
    try:
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, registry=Registry()).validate(value)
    except ValidationError:
        return False
    except (SchemaError, Unresolvable) as exc:
        raise InvalidStep("invalid or unresolvable declared JSON schema") from exc
    return True


@dataclass
class Segment:
    id: str
    kind: str
    label: str
    value: object
    call: int | None = None
    key: str | None = None
    start: int = 0
    end: int = 0
    must_repair: bool = False

    def public(self):
        result = {"id": self.id, "kind": self.kind, "label": self.label, "value": self.value}
        if self.must_repair:
            result["must_repair"] = True
        return result


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?:[^\r\n]*)$")
_FILE = re.compile(r"^\*\*\* (Update|Add|Delete) File: (.+)$")
_PATCH_KEYS = {"patch", "diff", "input", "patch_text", "patchText"}


def _bounds(lines):
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    return offsets


def _unified_hunk(lines):
    head = _HUNK.fullmatch(lines[0].rstrip("\r\n")) if lines else None
    if not head:
        raise InvalidStep("invalid unified hunk header")
    old, old_count, new, new_count = head.groups()
    old_count = 1 if old_count is None else int(old_count)
    new_count = 1 if new_count is None else int(new_count)
    left = right = 0
    if len(lines) < 2:
        raise InvalidStep("empty unified hunk")
    for line in lines[1:]:
        if line.rstrip("\r\n") == "\\ No newline at end of file":
            continue
        if line[:1] not in {" ", "-", "+"}:
            raise InvalidStep("invalid line in unified hunk")
        left += line[0] in " -"
        right += line[0] in " +"
    if (left, right) != (old_count, new_count):
        raise InvalidStep("unified hunk line counts do not match its header")
    return int(old), old_count, int(new), new_count


def _unified_ranges(lines):
    offsets = _bounds(lines)
    spans = []
    i = 0
    while i < len(lines):
        # git extended headers precede a ---/+++ file pair.
        if lines[i].startswith(
            (
                "diff --git ",
                "index ",
                "new file mode ",
                "deleted file mode ",
                "old mode ",
                "new mode ",
                "similarity index ",
                "rename from ",
                "rename to ",
            )
        ):
            i += 1
            continue
        if (
            not lines[i].startswith("--- ")
            or i + 1 >= len(lines)
            or not lines[i + 1].startswith("+++ ")
        ):
            raise InvalidStep("expected a unified file header pair")
        i += 2
        seen = False
        last_old = last_new = None
        while i < len(lines) and lines[i].startswith("@@"):
            start = i
            head = _HUNK.fullmatch(lines[i].rstrip("\r\n"))
            if not head:
                raise InvalidStep("invalid unified hunk header")
            old_left = int(head.group(2) or "1")
            new_left = int(head.group(4) or "1")
            i += 1
            while i < len(lines) and (old_left or new_left):
                p = lines[i][:1]
                if p not in {" ", "-", "+"}:
                    if lines[i].rstrip("\r\n") == "\\ No newline at end of file":
                        i += 1
                        continue
                    break
                old_left -= p in " -"
                new_left -= p in " +"
                if min(old_left, new_left) < 0:
                    raise InvalidStep("unified hunk has extra lines")
                i += 1
            if i < len(lines) and lines[i].rstrip("\r\n") == "\\ No newline at end of file":
                i += 1
            old, nold, new, nnew = _unified_hunk(lines[start:i])
            old_index = old - int(nold > 0)
            new_index = new - int(nnew > 0)
            if min(old_index, new_index) < 0:
                raise InvalidStep("invalid hunk start line")
            if last_old is not None:
                old_gap, new_gap = old_index - last_old, new_index - last_new
                if min(old_gap, new_gap) < 0 or old_gap != new_gap:
                    raise InvalidStep("inconsistent positions between unified hunks")
            last_old, last_new = old_index + nold, new_index + nnew
            spans.append((offsets[start], offsets[i], "unified_hunk"))
            seen = True
        if not seen:
            raise InvalidStep("unified file patch has no hunks")
    if not spans:
        raise InvalidStep("unified patch has no hunks")
    return spans


def _apply_ranges(lines):
    offsets = _bounds(lines)
    if len(lines) < 3 or lines[-1].rstrip("\r\n") != "*** End Patch":
        raise InvalidStep("apply_patch has no end marker")
    spans = []
    i = 1
    while i < len(lines) - 1:
        header = _FILE.fullmatch(lines[i].rstrip("\r\n"))
        if not header:
            raise InvalidStep("invalid apply_patch file header")
        mode = header.group(1)
        file_start = i
        i += 1
        if mode == "Delete":
            spans.append((offsets[file_start], offsets[i], "delete_file"))
            continue
        if mode == "Update" and lines[i].startswith("*** Move to: "):
            i += 1
        before = len(spans)
        while i < len(lines) - 1 and not _FILE.fullmatch(lines[i].rstrip("\r\n")):
            start = i
            if mode == "Update" and (lines[i].rstrip("\r\n") == "@@" or lines[i].startswith("@@ ")):
                i += 1
            body = i
            while i < len(lines) - 1 and lines[i][:1] in (
                {"+"} if mode == "Add" else {" ", "-", "+"}
            ):
                i += 1
            if i == body:
                raise InvalidStep("empty or invalid apply_patch edit")
            if mode == "Update" and lines[i].rstrip("\r\n") == "*** End of File":
                i += 1
            spans.append(
                (offsets[start], offsets[i], "apply_hunk" if mode == "Update" else "add_file")
            )
        if len(spans) == before:
            raise InvalidStep("apply_patch file has no edit")
    if not spans:
        raise InvalidStep("apply_patch has no edit")
    return spans


def patch_spans(text):
    """Return (start, end, format) for supported plain or fenced patches."""
    lines = text.splitlines(keepends=True)
    if not lines:
        return []
    first = lines[0].rstrip("\r\n")
    if first in {"```diff", "```patch"}:
        if lines[-1].rstrip("\r\n") != "```":
            raise InvalidStep("unterminated patch fence")
        spans = patch_spans("".join(lines[1:-1]))
        if not spans:
            raise InvalidStep("unrecognized fenced patch")
        offset = len(lines[0])
        return [(a + offset, b + offset, kind) for a, b, kind in spans]
    if first == "*** Begin Patch":
        return _apply_ranges(lines)
    if first.startswith(("diff --git ", "--- ", "@@ ")):
        return _unified_ranges(lines)
    return []


def _parts(text, prefix, call=None, key=None):
    spans = patch_spans(text)
    if not spans:
        return []
    return [
        Segment(f"{prefix}.hunk.{i}", kind, f"patch part {i}", text[a:b], call, key, a, b)
        for i, (a, b, kind) in enumerate(spans, start=1)
    ]


def _text_parts(content):
    patches = _parts(content, "text")
    if patches:
        return patches
    # A flat list has explicit independent entries. Keep prose, nested lists,
    # multiline items and Markdown code blocks together.
    lines = content.splitlines(keepends=True)
    if len(lines) >= 2:
        offset = 0
        items = []
        for i, line in enumerate(lines, start=1):
            match = re.fullmatch(r"(?:[-*] |\d+[.)] )(\S[^\r\n]*)", line.rstrip("\r\n"))
            if match is None:
                break
            items.append(
                Segment(
                    f"text.{i}",
                    "text_item",
                    f"answer item {i}",
                    match[1],
                    start=offset + match.start(1),
                    end=offset + match.end(1),
                )
            )
            offset += len(line)
        else:
            return items
    return [Segment("text.1", "text", "answer", content)]


def split_message(message, tools, *, repair_schema=False):
    if message.get("function_call") is not None:
        raise InvalidStep("legacy function_call is unsupported; use tool_calls")
    declared = {}
    for tool in tools:
        fn = tool.get("function", {}) if isinstance(tool, dict) else {}
        if (
            not isinstance(tool, dict)
            or tool.get("type") != "function"
            or not isinstance(fn, dict)
            or not isinstance(fn.get("name"), str)
            or not fn["name"]
            or fn["name"] in declared
        ):
            raise InvalidStep("invalid function tool declaration")
        declared[fn["name"]] = fn.get("parameters", {})
    parts = []
    content = message.get("content")
    if content is not None and not isinstance(content, str):
        raise InvalidStep("assistant content must be text or null")
    if content and content.strip():
        parts.extend(_text_parts(content))
    calls = message.get("tool_calls")
    if calls is None:
        calls = []
    if not isinstance(calls, list):
        raise InvalidStep("tool_calls must be an array")
    ids = set()
    for i, call in enumerate(calls):
        if not isinstance(call, dict) or call.get("type") != "function":
            raise InvalidStep("invalid function call")
        cid = call.get("id")
        if not isinstance(cid, str) or not cid or cid in ids:
            raise InvalidStep("tool call IDs must be nonempty and unique")
        ids.add(cid)
        fn = call.get("function")
        if (
            not isinstance(fn, dict)
            or not isinstance(fn.get("name"), str)
            or fn["name"] not in declared
        ):
            raise InvalidStep("tool call must name a declared function")
        name = fn["name"]
        args = json_object(fn.get("arguments"))
        prefix = f"tool.{i + 1}"
        action = Segment(
            prefix, "tool_call", f"function call {i + 1}", {"name": name, "arguments": args}, i
        )
        if not matches_schema(args, declared[name]):
            if not repair_schema:
                raise InvalidStep("tool arguments do not match their declared schema")
            action.must_repair = True
            parts.append(action)
            continue
        pieces = []
        for key, val in args.items():
            if key in _PATCH_KEYS and isinstance(val, str):
                pieces = _parts(val, prefix, i, key)
                if pieces:
                    break
        if name in {"apply_patch", "apply_diff"} and not pieces:
            raise InvalidStep("unrecognized patch arguments for patch tool")
        parts.extend(pieces or [action])
    if not parts:
        raise InvalidStep("assistant produced no actionable content")
    return parts


def apply_repairs(message, segments, replacements, tools):
    result = copy.deepcopy(message)
    splices = defaultdict(list)
    text_edits = []
    for seg in segments:
        if seg.id not in replacements:
            continue
        value = replacements[seg.id]
        if seg.kind == "tool_call":
            if (
                not isinstance(value, dict)
                or set(value) != {"name", "arguments"}
                or not isinstance(value["name"], str)
                or not isinstance(value["arguments"], dict)
            ):
                raise InvalidStep("replacement tool must give its name and argument object")
            result["tool_calls"][seg.call]["function"] = {
                "name": value["name"],
                "arguments": json.dumps(value["arguments"], ensure_ascii=False),
            }
        elif not isinstance(value, str) or not value.strip():
            raise InvalidStep("replacement text must be nonempty")
        elif seg.kind == "text":
            result["content"] = value
        elif seg.kind == "text_item":
            if (
                len(value.splitlines()) != 1
                or not value[0].strip()
                or value != value.rstrip("\r\n")
            ):
                raise InvalidStep("text item repair crosses a list boundary")
            text_edits.append((seg, value))
        else:
            if seg.kind == "unified_hunk":
                old = _unified_hunk(seg.value.splitlines(keepends=True))
                new = _unified_hunk(value.splitlines(keepends=True))
                if old[:3] != new[:3]:
                    raise InvalidStep("repair changes the target hunk's source range or position")
            if seg.kind == "delete_file" and value != seg.value:
                raise InvalidStep("cannot retarget a file deletion inside a hunk repair")
            splices[seg.call, seg.key].append((seg, value))
    for seg, value in reversed(text_edits):
        text = result["content"]
        result["content"] = text[: seg.start] + value + text[seg.end :]
    for (call, key), changes in splices.items():
        fn = None if call is None else result["tool_calls"][call]["function"]
        args = {} if fn is None else json_object(fn["arguments"])
        source = result["content"] if fn is None else args[key]
        old_spans = patch_spans(source)
        for seg, value in sorted(changes, key=lambda item: item[0].start, reverse=True):
            source = source[: seg.start] + value + source[seg.end :]
        new_spans = patch_spans(source)
        if [k for _, _, k in old_spans] != [k for _, _, k in new_spans]:
            raise InvalidStep("repair crosses a patch boundary")
        # Verify every resulting hunk equals exactly its selected replacement
        # or its untouched original. File headers cannot be injected at a splice.
        originals = [s for s in segments if s.call == call and s.key == key and s.kind != "text"]
        if [source[a:b] for a, b, _ in new_spans] != [
            replacements.get(s.id, s.value) for s in originals
        ]:
            raise InvalidStep("repair adds content outside an addressable hunk")
        if fn is None:
            result["content"] = source
        else:
            args[key] = source
            fn["arguments"] = json.dumps(args, ensure_ascii=False)
    split_message(result, tools)
    return result
