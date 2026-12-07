"""Launch system programs with their own libraries when SpecHarness is bundled."""

import os
import shutil
import subprocess
import sys
import webbrowser


def external_environment():
    env = os.environ.copy()
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    return env


def open_browser(url):
    try:
        if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
            program = shutil.which("xdg-open")
            if not program:
                return False
            opened = subprocess.run(
                [program, url],
                env=external_environment(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            return opened.returncode == 0
        return webbrowser.open(url)
    except (OSError, webbrowser.Error):
        return False
