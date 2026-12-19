"""Keep the three public entry points aligned when the workspace changes."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_english_readme_matches_project_home():
    assert (ROOT / "README.md").read_bytes() == (ROOT / "README.en.md").read_bytes()


def test_readmes_share_commands_and_link_to_local_screenshots():
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    chinese = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    commands = r"```sh\n(.*?)\n```"
    assert re.findall(commands, english, re.S) == re.findall(commands, chinese, re.S)
    for text, folder in ((english, "assets"), (chinese, "assets/zh-CN")):
        for view in (
            "workbench",
            "replay",
            "routing",
            "evaluation",
            "measured",
            "acceptance",
            "scenarios",
            "background",
            "approval",
            "notes",
        ):
            path = f"{folder}/specharness-{view}.png"
            assert f"]({path})" in text
            assert (ROOT / path).is_file()
