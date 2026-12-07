"""Verify a native SpecHarness release archive without contacting model providers."""

import argparse
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from zipfile import ZipFile

REQUIRED = {"LICENSE", "NOTICE", "specharness.md", "THIRD-PARTY-LICENSES/Python/LICENSE.txt"}


def unpack_executable(asset, directory):
    name = "SpecHarness.exe" if os.name == "nt" else "SpecHarness"
    path = directory / name
    if asset.name.endswith(".zip") and os.name == "nt":
        with ZipFile(asset) as release:
            if not REQUIRED | {name} <= set(release.namelist()):
                raise ValueError("The Windows ZIP is missing expected release files.")
            with release.open(name) as source, path.open("wb") as target:
                shutil.copyfileobj(source, target)
    elif asset.name.endswith(".tar.gz") and os.name != "nt":
        with open_tar(asset, "r:gz") as release:
            if not REQUIRED | {name} <= set(release.getnames()):
                raise ValueError("The release archive is missing expected release files.")
            member = release.getmember(name)
            if not member.isfile() or member.mode & 0o111 != 0o111:
                raise ValueError("The archive must contain an executable SpecHarness file.")
            with release.extractfile(member) as source, path.open("wb") as target:
                shutil.copyfileobj(source, target)
        path.chmod(0o755)
    else:
        raise ValueError("Run the smoke test on the system matching the release archive.")
    return path


def cli(executable, *args):
    return subprocess.run(
        [str(executable), *args],
        check=True,
        capture_output=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    ).stdout


def startup_port(process, log):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        output = log.read_bytes()
        match = re.search(rb"(?m)^SpecHarness http://127\.0\.0\.1:(\d+)/", output)
        if match:
            return int(match[1])
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise RuntimeError(f"The workbench did not start:\n{log.read_text(errors='replace')}")


def stop_server(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # Signal the group so the one-file launcher can wait for the server and clean up.
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT)
            process.wait(timeout=5)
            return
        except (OSError, subprocess.TimeoutExpired):
            pass
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=12
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=10)


def request(port, path, method="GET"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=25)
    try:
        connection.request(method, path)
        with connection.getresponse() as response:
            body = response.read()
            if response.status != 200:
                raise RuntimeError(f"{method} {path}: HTTP {response.status} {body[:500]!r}")
            return body
    finally:
        connection.close()


def check_workbench(executable, directory):
    log = directory / "workbench.log"
    with log.open("wb") as output:
        process = subprocess.Popen(
            [str(executable), "--port", "0", "--data-dir", str(directory / "state")],
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        try:
            port = startup_port(process, log)
            if json.loads(request(port, "/healthz")) != {"status": "ok"}:
                raise RuntimeError("Unexpected workbench health response.")
            if b"SpecHarness" not in request(port, "/") or not request(port, "/static/app.js"):
                raise RuntimeError("The executable did not serve the workbench assets.")
            models = json.loads(request(port, "/v1/models"))["data"]
            if not any(model["id"] == "specharness" for model in models):
                raise RuntimeError("The OpenAI-compatible endpoint is missing the gateway model.")
            if not {"weak", "strong"} <= json.loads(request(port, "/api/setup"))["config"].keys():
                raise RuntimeError("The model setup endpoint is missing the two roles.")
            demo = json.loads(request(port, "/api/demo?scope=demo", "POST"))
            if demo["status"] != "success" or demo["scope"] != "demo":
                raise RuntimeError(f"The built-in demo did not pass its frozen tests: {demo!r}")
        finally:
            stop_server(process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="specharness-smoke-") as scratch:
        directory = Path(scratch)
        executable = unpack_executable(args.archive, directory)
        if cli(executable, "--version").strip() != f"SpecHarness {args.version}":
            raise RuntimeError("Unexpected executable version.")
        report = json.loads(cli(executable, "lab", "--json"))
        if not (
            report["scope"] == "demo"
            and report["case_count"] > 0
            and report["groups"]["adaptive"]["successful_tasks"] == report["case_count"]
        ):
            raise RuntimeError("The executable did not pass the offline Lab scenarios.")
        check_workbench(executable, directory)
    print(f"Verified {args.archive.name}: version, Lab, workbench API and bundled demo tests.")


if __name__ == "__main__":
    main()
