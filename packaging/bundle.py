"""Assemble portable and source archives from finished release assets."""

import os
import sys
import sysconfig
from gzip import GzipFile
from hashlib import file_digest
from importlib.metadata import distribution
from io import BytesIO
from pathlib import Path, PurePosixPath
from tarfile import TarInfo
from tarfile import open as open_tar
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RUNTIME_DEPENDENCIES = (
    "attrs",
    "jsonschema",
    "jsonschema-specifications",
    "pyinstaller",
    "referencing",
    "rpds-py",
    "typing-extensions",
)


def add_file(archive, name, data, mode=0o644):
    entry = ZipInfo(name, date_time=(2021, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = (0o100000 | mode) << 16
    archive.writestr(entry, data, compress_type=ZIP_DEFLATED)


def runtime_licenses():
    for root in (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib"))):
        for name in ("LICENSE.txt", "LICENSE"):
            license_file = root / name
            if license_file.is_file():
                break
        else:
            continue
        break
    else:
        raise FileNotFoundError("The CPython build did not include its license file.")
    yield "THIRD-PARTY-LICENSES/Python/LICENSE.txt", license_file.read_bytes()
    for name in RUNTIME_DEPENDENCIES:
        package = distribution(name)
        for file in package.files or ():
            parts = file.parts
            if len(parts) >= 3 and parts[0].endswith(".dist-info") and parts[1] == "licenses":
                target = PurePosixPath("THIRD-PARTY-LICENSES", name, *parts[2:])
                yield target.as_posix(), package.locate_file(file).read_bytes()


def windows_archive(folder):
    with ZipFile(folder / "SpecHarness-Windows-x64.zip", "w") as archive:
        for name in ("SpecHarness.exe", "specharness.md", "LICENSE", "NOTICE"):
            add_file(archive, name, (folder / name).read_bytes())
        for name, data in runtime_licenses():
            add_file(archive, name, data)


def unix_archive(executable, repo, asset):
    epoch = 1609459200
    files = (
        ("SpecHarness", executable.read_bytes(), 0o755),
        ("specharness.md", (repo / "docs/specharness.md").read_bytes(), 0o644),
        *((name, (repo / name).read_bytes(), 0o644) for name in ("LICENSE", "NOTICE")),
        *((name, data, 0o644) for name, data in runtime_licenses()),
    )
    temp = None
    try:
        with NamedTemporaryFile(dir=asset.parent, prefix=".specharness-", delete=False) as handle:
            temp = Path(handle.name)
            with GzipFile(filename="", fileobj=handle, mode="wb", mtime=epoch) as compressed:
                with open_tar(fileobj=compressed, mode="w") as archive:
                    for name, data, mode in files:
                        entry = TarInfo(name)
                        entry.size = len(data)
                        entry.mode = mode
                        entry.mtime = epoch
                        archive.addfile(entry, BytesIO(data))
        temp.chmod(0o644)
        os.link(temp, asset)
    finally:
        if temp is not None:
            temp.unlink()


def github_archive(folder, version):
    source = folder / f"specharness-{version}.tar.gz"
    if not source.is_file():
        return
    archive_path = folder / f"SpecHarness-{version}-GitHub-source.zip"
    with open_tar(source) as tar, ZipFile(archive_path, "w") as archive:
        for member in tar:
            if not member.isfile():
                continue
            relative = PurePosixPath(*PurePosixPath(member.name).parts[1:])
            if relative == PurePosixPath("PKG-INFO"):
                continue
            target = PurePosixPath(f"SpecHarness-{version}") / relative
            with tar.extractfile(member) as file:
                add_file(archive, target.as_posix(), file.read(), member.mode)


def write_checksums(folder):
    checksums = []
    for asset in sorted(folder.iterdir()):
        if asset.suffix in {".exe", ".whl", ".zip"} or asset.name.endswith(".tar.gz"):
            with asset.open("rb") as file:
                digest = file_digest(file, "sha256").hexdigest()
            checksums.append(f"{digest}  {asset.name}\n")
    (folder / "SHA256SUMS.txt").write_text("".join(checksums), encoding="ascii", newline="\n")


if __name__ == "__main__":
    if sys.argv[1] == "unix":
        unix_archive(*(Path(value) for value in sys.argv[2:]))
    else:
        folder = Path(sys.argv[1])
        windows_archive(folder)
        github_archive(folder, sys.argv[2])
        write_checksums(folder)
