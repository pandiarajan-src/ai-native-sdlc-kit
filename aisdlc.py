#!/usr/bin/env python3
"""Start the hub on Windows, macOS or Linux: python aisdlc.py deploy claude PATH

Uses uv when present, otherwise sets up a local .venv on the first run. Only needs the standard library.
"""
import os
import shutil
import subprocess
import sys

HUB = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HUB, ".venv")
WINDOWS = os.name == "nt"
VENV_PYTHON = os.path.join(VENV, "Scripts" if WINDOWS else "bin", "python.exe" if WINDOWS else "python")
CHECK = "import sys; sys.exit(sys.version_info < (3, 11))"


def find_python():
    """This Python if it is new enough, otherwise another one on this machine."""
    if sys.version_info >= (3, 11):
        return sys.executable
    for name in ("python3.14", "python3.13", "python3.12", "python3.11", "python3", "python"):
        path = shutil.which(name)
        if path and subprocess.call([path, "-c", CHECK], stderr=subprocess.DEVNULL) == 0:
            return path
    sys.exit("aisdlc needs Python 3.11 or newer, or uv (https://docs.astral.sh/uv/).")


def prepare_venv():
    """Create .venv, or refresh it after pyproject.toml changed."""
    with open(os.path.join(HUB, "pyproject.toml"), "rb") as file:
        wanted = file.read()
    stamp = os.path.join(VENV, "aisdlc-installed.toml")
    if os.path.exists(VENV_PYTHON) and os.path.exists(stamp):
        with open(stamp, "rb") as file:
            if file.read() == wanted:
                return
    print("Setting up .venv, this takes a minute ...", file=sys.stderr, flush=True)
    if not os.path.exists(VENV_PYTHON):
        subprocess.check_call([find_python(), "-m", "venv", VENV])
    subprocess.check_call([VENV_PYTHON, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--editable", HUB])
    with open(stamp, "wb") as file:
        file.write(wanted)


def main():
    uv = shutil.which("uv")
    if uv:
        command = [uv, "run", "--quiet", "--no-dev", "--project", HUB, "python", "-m", "aisdlc.cli"]
    else:
        try:
            prepare_venv()
        except subprocess.CalledProcessError as error:
            return f"Could not set up .venv: {error}"
        command = [VENV_PYTHON, "-m", "aisdlc.cli"]
    # UTF8: Windows otherwise reads and prints text in an older encoding. SAFEPATH: never import code from the current folder.
    env = dict(os.environ, PYTHONUTF8="1", PYTHONSAFEPATH="1")
    try:
        return subprocess.call(command + sys.argv[1:], env=env)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
