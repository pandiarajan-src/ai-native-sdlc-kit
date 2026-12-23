import os
import shutil
import subprocess
import sys

import pytest

from aisdlc import cli, offline
from aisdlc.hub import HUB


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    folder = tmp_path / "my bundle/offline"
    folder.mkdir(parents=True)
    monkeypatch.setattr(offline, "FOLDER", folder)
    monkeypatch.setattr(os, "environ", dict(os.environ))
    return folder


def test_git_reads_the_copies_in_the_bundle(bundle):
    copy = bundle / "git/some/pack.git"
    subprocess.run(["git", "init", "-q", tmp := bundle / "work"], check=True)
    subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x", "--allow-empty"], check=True)
    subprocess.run(["git", "clone", "-q", "--bare", tmp, copy], check=True)
    offline.start()
    result = subprocess.run(["git", "ls-remote", "https://github.com/some/pack.git", "HEAD"], capture_output=True, text=True, env=os.environ)
    assert result.stdout.endswith("HEAD\n")


def test_commands_change_only_in_a_bundle(bundle, monkeypatch):
    monkeypatch.setattr(offline, "_unpack", lambda name: f"/tmp/{name}")
    assert offline.adapt(["uv", "tool", "install", "x"]) == ["uv", "tool", "install", "x"]
    assert offline.adapt(["pnpm", "install"]) == [*offline.NPM_EXEC_PNPM, "install", "--offline", "--store-dir", "/tmp/pnpm"]
    assert os.environ["npm_config_cache"] == "/tmp/npm"
    shutil.rmtree(bundle)
    assert offline.adapt(["pnpm", "install"]) == ["pnpm", "install"]


@pytest.mark.parametrize("command", [["sync"], ["catalog"], ["bundle", "--for", "linux"]])
def test_commands_that_need_a_network_are_refused(bundle, command, capsys):
    assert cli.main(command) == 1
    assert "bundle for machines with no network" in capsys.readouterr().err


def test_damaged_bundle_is_refused(tmp_path):
    (tmp_path / "offline").mkdir()
    shutil.copy2(HUB / "aisdlc.py", tmp_path)
    shutil.copy2(HUB / "pyproject.toml", tmp_path)
    (tmp_path / "offline/SHA256SUMS").write_text(f"{'0' * 64}  pyproject.toml\n{'0' * 64}  offline/npm.zip\n")
    result = subprocess.run([sys.executable, tmp_path / "aisdlc.py", "deploy", "claude", "."], capture_output=True, text=True)
    assert result.returncode == 1
    assert "pyproject.toml (changed)" in result.stderr and "offline/npm.zip (missing)" in result.stderr
    assert not (tmp_path / ".venv").exists()
