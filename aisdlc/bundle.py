"""Make one zip that works on a machine with no network: this hub, all packs, and the programs they need."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from . import programs
from .hub import HUB, HubError, Item
from .offline import NPM_EXEC_PNPM

# system: (uv platform, pip platforms, npm os, npm cpu)
SYSTEMS = {
    "windows": ("x86_64-pc-windows-msvc", ["win_amd64"], "win32", "x64"),
    "linux": ("x86_64-manylinux_2_28", ["manylinux2014_x86_64", "manylinux_2_28_x86_64"], "linux", "x64"),
    "macos": ("aarch64-apple-darwin", ["macosx_11_0_arm64", "macosx_12_0_arm64", "macosx_14_0_arm64"], "darwin", "arm64"),
}
PYTHONS = ("3.11.9", "3.12", "3.13", "3.14")
HUB_FILES = ("aisdlc.py", "aisdlc", "catalog.yaml", "catalog.contents.json", "pyproject.toml", "README.md", "docs", "my")
NAME = "aisdlc-offline"  # the folder inside the zip


def _run(command: list[str], folder: Path | None = None, **env: str) -> None:
    command = [shutil.which(command[0]) or command[0], *command[1:]]
    result = subprocess.run(command, cwd=folder, env={**os.environ, **env}, text=True, encoding="utf-8", errors="replace",
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        raise HubError(f"This step failed: {' '.join(map(str, command))}\n" + "\n".join(result.stdout.strip().splitlines()[-15:]))


def _copy_packs(packs: list[Item], folder: Path) -> None:
    """A small Git copy of each pack, with only the approved commit."""
    def copy_pack(pack: Item) -> None:
        copy = folder / pack.git.removeprefix("https://github.com/")
        _run(["git", "init", "--quiet", "--bare", "--template=", str(copy)])
        _run(["git", "-C", str(copy), "fetch", "--quiet", "--depth", "1", pack.git, f"{pack.ref}:refs/heads/main"])
        _run(["git", "-C", str(copy), "symbolic-ref", "HEAD", "refs/heads/main"])
        _run(["git", "-C", str(copy), "config", "uploadpack.allowAnySHA1InWant", "true"])

    with ThreadPoolExecutor(4) as pool:
        # A tool comes from npm, so nothing is installed from its repository.
        list(pool.map(copy_pack, [pack for pack in packs if not pack.server]))


def _download_python(specs: list[str], system: str, folder: Path) -> None:
    uv_platform, pip_platforms, _, _ = SYSTEMS[system]
    platforms = [arg for name in pip_platforms for arg in ("--platform", name)]

    def download(python: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for number, wanted in enumerate(specs):
                # uv makes the list, because pip leaves out packages that only the other system or Python needs.
                asked, full = Path(tmp) / f"{number}.in", Path(tmp) / f"{number}.txt"
                asked.write_text("\n".join(wanted), encoding="utf-8")
                _run([sys.executable, "-m", "uv", "pip", "compile", "--quiet", "--only-binary=:all:", "--python-platform", uv_platform,
                      "--python-version", python, "--output-file", str(full), str(asked)], UV_PYTHON_DOWNLOADS="never")
                # Without the conditions, which pip would check against this machine.
                lines = full.read_text(encoding="utf-8").splitlines()
                pins = [line.split(";")[0].strip() for line in lines if "==" in line and line[0] not in "# "]
                _run([sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--only-binary=:all:", "--no-deps",
                      "--python-version", python, "--implementation", "cp", *platforms, "--dest", tmp, *pins])
            for file in Path(tmp).glob("*.whl"):
                shutil.copy2(file, folder)

    folder.mkdir()
    with ThreadPoolExecutor() as pool:
        list(pool.map(download, PYTHONS))


def _download_npm(specs: list[str], system: str, folder: Path) -> None:
    *_, npm_os, cpu = SYSTEMS[system]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for spec in specs:
            _run(["npm", "install", "--global", "--ignore-scripts", "--prefix", tmp, "--cache", str(folder), f"--os={npm_os}",
                  f"--cpu={cpu}", spec])


def _download_pnpm(pack: Item, system: str, copies: Path, npm_cache: Path, folder: Path) -> None:
    """The npm packages that a pack needs to build itself."""
    *_, npm_os, cpu = SYSTEMS[system]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        _run(["git", "clone", "--quiet", str(copies / pack.git.removeprefix("https://github.com/")), tmp])
        project = Path(tmp) / pack.path
        with (project / "pnpm-workspace.yaml").open("a", encoding="utf-8") as file:
            file.write(f"\nsupportedArchitectures:\n  os: [{npm_os}]\n  cpu: [{cpu}]\n")
        _run([*NPM_EXEC_PNPM, "fetch", "--store-dir", str(folder)], project, npm_config_cache=str(npm_cache))
    shutil.rmtree(npm_cache / "_npx", ignore_errors=True)  # an unpacked pnpm for this system; the downloads next to it are enough


def _zip_folder(source: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as file:
        for path in sorted(p for p in source.rglob("*") if p.is_file()):
            file.write(path, path.relative_to(source).as_posix())


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def make(packs: list[Item], system: str, output: Path, say=print) -> Path:
    needs = programs.collect(packs)
    ways = [way for need in needs for way in need.install]
    npm = [way[-1] for way in ways if way[0] == "npm"]
    tools = [[way[-1]] for way in ways if way[0] == "uv"]
    to_build = [need.packs[0] for need in needs if need.folder]
    if (npm or to_build) and not shutil.which("npm"):
        raise HubError("Making a bundle needs Node.js on this machine: https://nodejs.org")

    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root, work = Path(tmp) / NAME, Path(tmp) / "work"
        offline = root / "offline"
        offline.mkdir(parents=True)
        for name in HUB_FILES:
            if (HUB / name).is_dir():
                shutil.copytree(HUB / name, root / name, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
            elif (HUB / name).exists():
                shutil.copy2(HUB / name, root / name)
        say(f"  {len(packs)} vendor packs ...", flush=True)
        _copy_packs(packs, offline / "git")
        say("  Python packages ...", flush=True)
        # hatchling and editables are what pip needs to set up the hub itself.
        _download_python([[*_dependencies(), "hatchling", "editables"], *tools], system, offline / "python")
        say("  Node.js packages ...", flush=True)
        _download_npm(npm, system, work / "npm")
        for pack in to_build:
            _download_pnpm(pack, system, offline / "git", work / "npm", work / "pnpm")
        for name in ("npm", "pnpm"):
            if (work / name).exists():
                _zip_folder(work / name, offline / f"{name}.zip")
        (offline / "bundle.json").write_text(json.dumps({"system": system, "made": f"{date.today()}"}) + "\n", encoding="utf-8")

        say("  Checksums and zip ...", flush=True)
        # Your own skills are left out, so you can still edit them on the other machine.
        files = sorted(p for p in root.rglob("*") if p.is_file() and p.relative_to(root).parts[0] != "my")
        sums = "".join(f"{_sha256(p)}  {p.relative_to(root).as_posix()}\n" for p in files)
        (offline / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
        target = output / f"aisdlc-{system}-{date.today()}.zip"
        part = target.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as file:
            for path in sorted(p for p in root.rglob("*") if p.is_file()):
                packed = path.suffix in (".zip", ".whl", ".pack")
                file.write(path, path.relative_to(root.parent).as_posix(), zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
        os.replace(part, target)
    say(f"\nMade {target} ({target.stat().st_size / 1e6:.0f} MB)\nSHA-256: {_sha256(target)}")
    return target


def _dependencies() -> list[str]:
    import tomllib
    return tomllib.loads((HUB / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
