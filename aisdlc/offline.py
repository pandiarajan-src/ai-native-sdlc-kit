"""When this hub was unzipped from a bundle, use only what is in its offline/ folder."""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .hub import HUB, HubError

FOLDER = HUB / "offline"
# The pnpm in the bundle. A newer one on the machine could not read the packages that were saved for this one.
NPM_EXEC_PNPM = ["npm", "exec", "--yes", "--package=pnpm@10", "--", "pnpm"]


def active() -> bool:
    return FOLDER.is_dir()


def start() -> None:
    """Point Git, uv and npm at the bundle. The programs that this one starts inherit it."""
    if not active():
        return
    env = os.environ
    count = int(env.get("GIT_CONFIG_COUNT") or 0)
    env.update({
        "GIT_CONFIG_COUNT": str(count + 1),
        f"GIT_CONFIG_KEY_{count}": f"url.{(FOLDER / 'git').as_uri()}/.insteadOf",
        f"GIT_CONFIG_VALUE_{count}": "https://github.com/",
        # The copies have no history. Without this, Git keeps asking them for it until the memory is full.
        "GIT_NO_LAZY_FETCH": "1",
        "UV_OFFLINE": "1", "UV_NO_INDEX": "1", "UV_FIND_LINKS": str(FOLDER / "python"),
        "UV_PYTHON": getattr(sys, "_base_executable", sys.executable), "UV_PYTHON_DOWNLOADS": "never",
        "npm_config_offline": "true", "npm_config_audit": "false", "npm_config_fund": "false", "npm_config_update_notifier": "false",
        # uv comes with the bundle and is only in the hub's own environment.
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), env.get("PATH", "")]),
    })


def check_git() -> None:
    """Stop when this Git ignores GIT_NO_LAZY_FETCH, because it would never finish."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for args in (["init", "--quiet", tmp], ["-C", tmp, "config", "core.repositoryFormatVersion", "1"],
                     ["-C", tmp, "config", "extensions.partialClone", "origin"],
                     ["-C", tmp, "config", "remote.origin.url", (Path(tmp) / "none").as_uri()]):
            subprocess.run(["git", *args], check=True, capture_output=True)
        probe = subprocess.run(["git", "-C", tmp, "cat-file", "-e", "1" * 40], capture_output=True, text=True,
                               env={**os.environ, "GIT_TRACE": "1", "GIT_NO_LAZY_FETCH": "1"})
        if " fetch " in probe.stderr:
            raise HubError("This Git is too old to install from a bundle. Update it to 2.45 or newer: https://git-scm.com")


def _unpack(name: str) -> str:
    """Unzip npm.zip or pnpm.zip once into a temporary folder, which is deleted at the end."""
    if name not in _unpacked:
        _unpacked[name] = tempfile.mkdtemp(prefix="aisdlc-")
        atexit.register(shutil.rmtree, _unpacked[name], ignore_errors=True)
        with zipfile.ZipFile(FOLDER / f"{name}.zip") as file:
            file.extractall(_unpacked[name])
    return _unpacked[name]


_unpacked: dict[str, str] = {}


def adapt(command: list[str]) -> list[str]:
    """The same command, able to run from the bundle."""
    if not active() or command[0] not in ("npm", "pnpm"):
        return command
    os.environ["npm_config_cache"] = _unpack("npm")
    if command[0] == "npm":
        return command
    extra = ["--offline", "--store-dir", _unpack("pnpm")] if "install" in command else []
    return [*NPM_EXEC_PNPM, *command[1:], *extra]
