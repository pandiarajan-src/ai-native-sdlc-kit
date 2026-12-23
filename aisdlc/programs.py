"""Programs that some packs need on each developer's machine: check them, and install them after asking."""
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import offline
from .hub import HubError, Item

MARKER = ".aisdlc-ref"  # in a folder we built: the commit it came from


@dataclass
class Need:
    """One 'needs' entry of catalog.yaml. It is either a program or a built folder."""

    program: str
    version: str = ""  # the lowest version that works
    how: str = ""  # where to get it by hand
    install: list[list[str]] = field(default_factory=list)  # ways to install it; the first one available here is used
    folder: str = ""  # copy the pack here instead, then run the steps in it
    steps: list[list[str]] = field(default_factory=list)
    built: str = ""  # a file in the folder that the steps create
    packs: list[Item] = field(default_factory=list)


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split(".") if n)


def collect(items: list[Item]) -> list[Need]:
    """The needs of these packs, each program once with the highest version asked for."""
    needs: dict[str, Need] = {}
    for item in items:
        for raw in item.needs:
            need = needs.setdefault(raw["program"], Need(**raw))
            need.packs.append(item)
            if raw.get("version") and _numbers(raw["version"]) > _numbers(need.version):
                need.version = raw["version"]
    return list(needs.values())


def problem(need: Need) -> str:
    """What is wrong with it on this machine, or an empty string."""
    if need.folder:
        folder = Path(need.folder).expanduser()
        if not (folder / need.built).exists():
            return "missing"
        marker = folder / MARKER
        # Without our marker somebody installed it another way, so leave it alone.
        return "out of date" if marker.exists() and marker.read_text(encoding="utf-8").strip() != need.packs[0].ref else ""
    path = shutil.which(need.program)
    if not path:
        return "missing"
    try:
        result = subprocess.run([path, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return "does not start"
    if result.returncode:
        return "does not start"
    found = re.search(r"\d+(\.\d+)+", result.stdout + result.stderr)
    if need.version and found and _numbers(found[0]) < _numbers(need.version):
        return f"version {found[0]} is too old"
    return ""


def commands(need: Need) -> list[list[str]]:
    """The commands that install it here. Empty when the tool they start with is missing."""
    if need.folder:
        return need.steps if shutil.which("git") and all(shutil.which(step[0]) for step in need.steps) else []
    return next(([command] for command in need.install if shutil.which(command[0])), [])


def _run(command: list[str], folder: Path | None = None) -> None:
    shown = " ".join(command)
    command = offline.adapt(command)
    # The full path matters on Windows, where npm and pnpm are .cmd files.
    if subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=folder).returncode:
        raise HubError(f"This command failed: {shown}")


def install(need: Need) -> None:
    if not need.folder:
        for command in commands(need):
            _run(command)
        return
    pack, folder = need.packs[0], Path(need.folder).expanduser()
    if folder.exists() and not (folder / MARKER).exists():
        raise HubError(f"{folder} already exists and was not made by this tool. Move it away and try again.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        _run(["git", "init", "--quiet", tmp])
        _run(["git", "-C", tmp, "fetch", "--quiet", "--depth", "1", pack.git, pack.ref])
        _run(["git", "-C", tmp, "checkout", "--quiet", "FETCH_HEAD"])
        if folder.exists():
            shutil.rmtree(folder)
        shutil.copytree(Path(tmp) / pack.path, folder, ignore=shutil.ignore_patterns(".git"), symlinks=True)
    (folder / MARKER).write_text(pack.ref + "\n", encoding="utf-8")
    for step in need.steps:
        _run(step, folder)


def _path_hint(steps: list[list[str]]) -> str:
    """uv puts programs in a folder that may not be on the PATH yet."""
    if steps[0][0] != "uv":
        return ""
    folder = subprocess.run([shutil.which("uv"), "tool", "dir", "--bin"], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    return f". If that does not help, add this folder to your PATH: {folder}"


def check(items: list[Item], ask, assume_yes: bool = False) -> bool:
    """Report every program these packs need, offer to install what is missing, and return whether all is well.

    ask(question) returns True for yes. Pass None to only report."""
    broken = []
    needs = collect(items)
    for need in needs:
        wrong = problem(need)
        if wrong:
            broken.append(need)
        version = f" {need.version}+" if need.version else ""
        print(f"  {'missing' if wrong == 'missing' else 'problem' if wrong else 'ok     '} {need.program}{version}"
              f" (for {', '.join(p.name for p in need.packs)}){': ' + wrong if wrong and wrong != 'missing' else ''}")
    if not broken:
        return True

    failed = []
    for need in broken:
        # Looked up now, because an earlier install in this loop may have brought the tool it needs.
        steps = commands(need)
        shown = [" ".join(step) for step in steps]
        if need.folder and steps:
            shown.insert(0, f"copy {need.packs[0].name} to {need.folder}")
        if not steps:
            first = [c[0] for c in need.install or need.steps]
            hint = need.how or f"first install {' or '.join(dict.fromkeys(first))}, then run doctor again"
            print(f"\n{need.program}: install it yourself: {hint}")
        elif ask is None and not assume_yes:
            print(f"\n{need.program}: not installed. To install it, run doctor, which does this:")
            print("\n".join(f"  {line}" for line in shown))
        else:
            print(f"\n{need.program} would be installed on this machine with:")
            print("\n".join(f"  {line}" for line in shown), flush=True)
            if assume_yes or ask("Install it? [Y/n] "):
                try:
                    install(need)
                    wrong = problem(need)
                except (HubError, OSError) as error:
                    wrong = str(error)
                if not wrong:
                    print(f"{need.program} is ready.")
                    continue
                if wrong == "missing" and not need.folder:
                    wrong = f"installed, but this terminal cannot find it. Open a new terminal and run doctor again{_path_hint(steps)}"
                print(f"{need.program}: {wrong}")
        failed.append(need)
    if failed:
        print(f"\nStill to do: {', '.join(need.program for need in failed)}. The skills that use them will not work until then.")
    return not failed


def set_up(items: list[Item], path: Path, ask, assume_yes: bool = False) -> bool:
    """Run what some packs need once in every clone, after asking. Return whether nothing is left to do."""
    ready = True
    for item in items:
        if not item.setup or (path / item.setup["creates"]).exists():
            continue
        what, command = item.setup["what"], item.setup["run"]
        shown = " ".join(command)
        print(f"\n{item.name}: {what} is not made yet for this copy of the repository.")
        program = shutil.which(command[0])
        if not program:
            print(f"First install {command[0]}, then run doctor again.")
        elif not assume_yes and (ask is None or not ask(f"Make it now with: {shown} [Y/n] ")):
            print(f"To make it, run doctor, or run this in {path}:\n  {shown}")
        # DO_NOT_TRACK is a common way to ask a program not to send usage statistics.
        elif subprocess.run([program, *command[1:]], cwd=path, env={**os.environ, "DO_NOT_TRACK": "1"}).returncode:
            print(f"This command failed: {shown}")
        else:
            continue
        ready = False
    return ready
