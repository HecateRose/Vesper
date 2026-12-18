"""Check that both release downloads match their hashes and the staged build."""

import hashlib
import json
import zipfile
from pathlib import Path

version = json.loads(Path("package.json").read_text("utf8"))["version"]
release = Path("release")
stage = release / f"Vesper-{version}-x64"
packages = {f"Vesper-Portable-{version}-x64.zip", f"Vesper-Setup-{version}-x64.exe"}


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


for line in (release / "SHA256SUMS.txt").read_text("ascii").splitlines():
    expected, name = line.split()
    packages.remove(name)
    path = release / name
    assert sha(path) == expected, name
    print(name, path.stat().st_size, expected)
assert not packages
with zipfile.ZipFile(release / f"Vesper-Portable-{version}-x64.zip") as archive:
    paths = {
        p.relative_to(release).as_posix(): p for p in stage.rglob("*") if p.is_file()
    }
    assert len(paths) == len(archive.namelist()) and set(paths) == set(
        archive.namelist()
    )
    for name, path in paths.items():
        with archive.open(name) as src:
            assert hashlib.file_digest(src, "sha256").hexdigest() == sha(path), name
    print(f"Verified CRC and SHA-256 for {len(paths)} files")
for filename in ["model.int8.onnx", "tokens.txt"]:
    assert sha(Path(".cache/asr") / filename) == sha(
        stage / "runtime" / "asr" / filename
    )
    assert sha(Path(".cache/asr-en") / filename) == sha(
        stage / "runtime" / "asr-en" / filename
    )
print("PASS")
