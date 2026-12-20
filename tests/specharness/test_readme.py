"""Keep the three public entry points aligned when the workspace changes."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_english_readme_matches_project_home():
    assert (ROOT / "README.md").read_bytes() == (ROOT / "README.en.md").read_bytes()


def test_readme_demo_has_a_local_animation_and_reduced_motion_alternative():
    for name, folder in (("README.md", "assets"), ("README.zh-CN.md", "assets/zh-CN")):
        text = (ROOT / name).read_text(encoding="utf-8")
        picture = text.split("<picture>", 1)[1].split("</picture>", 1)[0]
        assert 'media="(prefers-reduced-motion: reduce)"' in picture
        assert f'srcset="{folder}/specharness-replay.png"' in picture
        assert (ROOT / folder / "specharness-replay.png").is_file()
        path = f"{folder}/specharness-demo.webp"
        assert f'src="{path}"' in picture
        data = (ROOT / path).read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"
        assert b"ANIM" in data and data.count(b"ANMF") > 1


def test_readmes_share_quick_start_and_link_to_localized_tours():
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    chinese = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    commands = r"```sh\n(.*?)\n```"
    blocks = re.findall(commands, english, re.S)
    assert blocks == re.findall(commands, chinese, re.S)
    assert len(blocks) == 1 and "uv run --locked specharness" in blocks[0]
    for text, folder, tour in (
        (english, "assets", "docs/tour.md"),
        (chinese, "assets/zh-CN", "docs/tour.zh-CN.md"),
    ):
        assert f"]({tour})" in text
        assert "![" not in text and text.count("<picture>") == 1
        guide = (ROOT / tour).read_text(encoding="utf-8")
        for base, body in ((ROOT, text), (ROOT / "docs", guide)):
            for url in re.findall(r"\]\(([^)]+)\)", body):
                if not url.startswith(("http:", "https:", "#")):
                    assert (base / url.split("#")[0]).is_file(), url
        for view in (
            "workbench",
            "replay",
            "routing",
            "evaluation",
            "measured",
            "acceptance",
            "scenarios",
            "recovery",
            "challenge",
            "coverage",
            "background",
            "approval",
            "notes",
        ):
            path = f"{folder}/specharness-{view}.png"
            assert f"](../{path})" in guide
            assert (ROOT / path).is_file()
