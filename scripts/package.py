"""Build from fresh inputs. Never pack files from an earlier portable install."""

import hashlib
import importlib.metadata as meta
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path


def version():
    value = json.loads(Path("package.json").read_text("utf8"))["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Expected a numeric release version in package.json")
    return value


def direct_child(parent, child):
    """Only move direct children of the designated build or release directory."""
    path = parent / child
    if (
        path.parent != parent
        or path.is_symlink()
        or path.is_junction()
        or path.resolve() != path
    ):
        raise ValueError(f"Unexpected path or link: {path}")
    return path


def validate_runtime(runtime):
    for f in runtime.rglob("*"):
        if f.is_symlink() or f.is_junction():
            raise ValueError("Links are not allowed in the frozen engine")
        name = f.name.lower()
        if (
            name
            in {"ipc.json", "location.json", "roles.previous.json", ".env", ".npmrc"}
            or name.startswith((".env.", "memory.db", "vesperdata"))
            or name.startswith("settings")
            and name.endswith(".json")
            or name.endswith((".pfx", ".p12", ".key", ".log"))
        ):
            raise ValueError(
                "Unexpected profile, signing material or log in the frozen engine"
            )


def populate(stage, out):
    stage.mkdir()
    shutil.copy2(out / "vesper.exe", stage / "Vesper.exe")
    shutil.copy2(out / "WebView2Loader.dll", stage)
    runtime = Path(
        os.environ.get("VESPER_FROZEN", "build/runtime/VesperEngine")
    ).resolve(strict=True)
    if not (runtime / "VesperEngine.exe").is_file():
        raise FileNotFoundError("Missing VesperEngine.exe in frozen build")
    validate_runtime(runtime)
    shutil.copytree(runtime, stage / "runtime")
    asr = stage / "runtime" / "asr"
    asr.mkdir(exist_ok=True)
    for model in ["model.int8.onnx", "tokens.txt"]:
        shutil.copy2(Path(".cache/asr") / model, asr / model)
    english = asr.with_name("asr-en")
    english.mkdir(exist_ok=True)
    for model in ["model.int8.onnx", "tokens.txt"]:
        shutil.copy2(Path(".cache/asr-en") / model, english / model)
    for f in ["README.md", "BUILD.md", "LICENSE", "THIRD_PARTY.md", "CONTROL_08.md", "ROADMAP.md"]:
        shutil.copy2(f, stage)
    lic = stage / "licenses"
    lic.mkdir(exist_ok=True)
    shutil.copy2("engine/freefall/LICENSE", lic / "Freefall.txt")
    shutil.copy2("ASR-LICENSE.txt", lic)
    for f in ["LICENSE", "THIRD_PARTY_LICENSES.md", "LICENSES/Apache-2.0.txt"]:
        shutil.copy2(
            Path("node_modules/opencc-js") / f, lic / ("OpenCC-" + Path(f).name)
        )
    packages = []
    for d in meta.distributions():
        n = d.metadata["name"]
        packages.append(
            n
            + " "
            + d.version
            + "  "
            + (
                d.metadata.get("License-Expression")
                or d.metadata.get("License")
                or "see distribution"
            ).splitlines()[0][:100]
        )
        for f in d.files or []:
            if "dist-info" in str(f) and f.name.lower().startswith(
                ("license", "copying", "notice")
            ):
                shutil.copyfile(d.locate_file(f), lic / (n + "-" + f.name))
    for n in ["react", "react-dom", "scheduler", "lucide-react", "@tauri-apps/api"]:
        for f in Path("node_modules", n).glob("LICENSE*"):
            shutil.copyfile(f, lic / (n.replace("/", "-") + "-" + f.name))
    path = (
        Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")) / "registry" / "src"
    )
    if path.is_dir():
        for p in tomllib.loads(Path("src-tauri/Cargo.lock").read_text("utf8"))[
            "package"
        ]:
            if "source" not in p:
                continue
            n = p["name"] + "-" + p["version"]
            for folder in path.glob("*/" + n):
                manifest = tomllib.loads((folder / "Cargo.toml").read_text("utf8"))[
                    "package"
                ]
                packages.append(n + "  " + manifest.get("license", ""))
                for f in folder.glob("LICENSE*"):
                    if f.is_file():
                        shutil.copyfile(f, lic / (n + "-" + f.name))
    (lic / "inventory.txt").write_text("\n".join(sorted(set(packages))), "utf8")


def publish(work, release, outputs):
    # The release root may contain other versions and user-created files.
    # Keep any same-name outputs as a reversible backup, including old hashes.
    backup = direct_child(work, "previous")
    sources = [
        (direct_child(work, name), direct_child(release, name)) for name in outputs
    ]
    for source, _ in sources:
        if not source.exists():
            raise FileNotFoundError(source)
    moved = []
    try:
        for _, dest in sources:
            if dest.exists():
                backup.mkdir(exist_ok=True)
                saved = direct_child(backup, dest.name)
                dest.rename(saved)
                moved.append((saved, dest))
        for source, dest in sources:
            source.rename(dest)
            moved.append((dest, source))
    except OSError:
        for new, old in reversed(moved):
            new.rename(old)
        raise
    if backup.exists():
        print("Earlier same-name outputs preserved at", backup)


def build(out):
    root = Path.cwd().resolve()
    version_id = version()
    build_root = direct_child(root, "build")
    release = direct_child(root, "release")
    build_root.mkdir(exist_ok=True)
    release.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="exports-", dir=build_root))
    stage = work / f"Vesper-{version_id}-x64"
    print("Staging clean files at", stage, flush=True)
    populate(stage, out)
    files = sorted(stage.rglob("*"))
    manifest = []
    for f in sorted(files, key=lambda f: len(f.parts), reverse=True):
        relative = str(f.relative_to(stage)).replace("$", "$$")
        manifest.append(
            ("Delete" if f.is_file() else "RMDir") + ' "$INSTDIR\\' + relative + '"'
        )
    (work / "uninstall-list.nsh").write_text("\n".join(manifest), "utf-8-sig")
    installer = os.getenv("MAKENSIS", "makensis")
    subprocess.run(
        [
            installer,
            "/INPUTCHARSET",
            "UTF8",
            "/V2",
            f"/DVESPER_VERSION={version_id}",
            f"/DVESPER_BUILD={work.name}",
            "scripts/installer.nsi",
        ],
        check=True,
    )
    setup = work / f"Vesper-Setup-{version_id}-x64.exe"
    portable = work / f"Vesper-Portable-{version_id}-x64.zip"
    with zipfile.ZipFile(
        portable, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5
    ) as dest:
        for f in files:
            if f.is_file():
                dest.write(f, f.relative_to(work))
    hashes = []
    for f in [portable, setup]:
        with f.open("rb") as stream:
            hashes.append(
                hashlib.file_digest(stream, "sha256").hexdigest() + "  " + f.name + "\n"
            )
    checksums = work / "SHA256SUMS.txt"
    checksums.write_text("".join(hashes), "ascii")
    publish(work, release, [stage.name, setup.name, portable.name, checksums.name])


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "src-tauri/target/release"))
