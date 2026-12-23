import os
import subprocess
import sys

import pytest

from aisdlc import cli, programs
from aisdlc.hub import Item, load_packs

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="uses shell scripts as stand-in programs")


@pytest.fixture
def bin(tmp_path, monkeypatch):
    """The only programs on PATH are the ones a test writes here, plus the system tools."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}/usr/bin{os.pathsep}/bin")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    def write(name, body):
        (folder / name).write_text(f"#!/bin/sh\n{body}\n")
        (folder / name).chmod(0o755)
    write.folder = folder
    return write


def item(*needs, id="demo", **more):
    return Item(id=id, name=id.title(), skills=["x"], agents=[], needs=list(needs), **more)


TOOL = {"program": "demo-tool", "version": "2.4", "install": [["no-such-installer", "x"], ["demo-installer", "demo-tool"]]}


def test_versions_are_compared_as_numbers(bin):
    need = programs.collect([item(TOOL)])[0]
    assert programs.problem(need) == "missing"
    for printed, wrong in (("v2.10.1", ""), ("demo 2.4.0 (x)", ""), ("2.3.9", "version 2.3.9 is too old")):
        bin("demo-tool", f"echo '{printed}'")
        assert programs.problem(need) == wrong
    bin("demo-tool", "exit 3")
    assert programs.problem(need) == "does not start"


def test_shared_program_is_listed_once_with_the_highest_version():
    needs = programs.collect([item({"program": "n"}, id="a"), item({"program": "n", "version": "22.0"}, id="b"),
                              item({"program": "n", "version": "9.5"}, id="c")])
    assert [(n.program, n.version, len(n.packs)) for n in needs] == [("n", "22.0", 3)]


def test_installs_with_the_first_available_installer_after_asking(bin):
    bin("demo-installer", f"printf '#!/bin/sh\\necho 2.4.1\\n' > {bin.folder}/$1; chmod +x {bin.folder}/$1")
    asked = []
    assert not programs.check([item(TOOL)], None)
    assert not programs.check([item(TOOL)], lambda q: bool(asked.append(q)))
    assert asked and not (bin.folder / "demo-tool").exists()
    assert programs.check([item(TOOL)], lambda _: True)
    assert programs.check([item(TOOL)], None)


def test_failed_install_does_not_stop_the_others(bin, capsys):
    bin("demo-installer", "exit 1")
    bin("other-installer", f"printf '#!/bin/sh\\n' > {bin.folder}/other; chmod +x {bin.folder}/other")
    other = {"program": "other", "install": [["other-installer"]]}
    assert not programs.check([item(TOOL, other)], None, assume_yes=True)
    out = capsys.readouterr().out
    assert "This command failed: demo-installer demo-tool" in out and "other is ready" in out
    assert "Still to do: demo-tool." in out


def test_says_what_to_do_when_no_installer_is_there(bin, capsys):
    assert not programs.check([item(TOOL)], None, assume_yes=True)
    assert "first install no-such-installer or demo-installer" in capsys.readouterr().out


def test_builds_a_folder_and_rebuilds_it_for_a_new_version(bin, tmp_path):
    vendor = tmp_path / "vendor"
    (vendor / "plugin").mkdir(parents=True)
    git = ["git", "-C", str(vendor), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", vendor], check=True)

    def release(text):
        (vendor / "plugin/source").write_text(text)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", text], check=True)
        return subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    bin("demo-build", "cp source built")
    need = {"program": "plugin", "folder": "~/.plugin", "built": "built", "steps": [["demo-build"]]}
    built = tmp_path / "home/.plugin/built"
    old = item(need, git=str(vendor), path="plugin", ref=release("one"))
    assert programs.check([old], None, assume_yes=True) and built.read_text() == "one"
    new = item(need, git=str(vendor), path="plugin", ref=release("two"))
    assert not programs.check([new], None)
    assert programs.check([new], None, assume_yes=True) and built.read_text() == "two"
    # A folder somebody else made is never replaced.
    built.unlink()
    (built.parent / programs.MARKER).unlink()
    assert not programs.check([new], None, assume_yes=True)
    assert (built.parent / "source").exists()


def test_doctor_reads_the_repository(bin, tmp_path, capsys, monkeypatch):
    assert cli.main(["doctor", str(tmp_path)]) == 1
    openspec = next(p for p in load_packs() if p.id == "openspec")
    (tmp_path / "apm.yml").write_text(f"name: x\ntargets: [claude]\ndependencies:\n  apm:\n    - git: {openspec.git}\n")
    bin("node", "echo v22.20.0")
    bin("openspec", "echo 2.4.2")
    assert cli.main(["doctor", str(tmp_path)]) == 0
    assert "Everything is ready" in capsys.readouterr().out
    bin("openspec", "echo 2.0.0")
    with pytest.raises(SystemExit):
        cli.main(["doctor", str(tmp_path)])


def test_setup_runs_once_per_clone_after_asking(bin, tmp_path, capsys):
    demo = item(setup={"what": "the map", "creates": ".map/db", "run": ["demo-map", "init"]})
    assert not programs.set_up([demo], tmp_path, None, assume_yes=True)
    assert "First install demo-map" in capsys.readouterr().out
    bin("demo-map", 'mkdir .map; echo "$1 $DO_NOT_TRACK" > .map/db')
    assert not programs.set_up([demo], tmp_path, None)
    assert not programs.set_up([demo], tmp_path, lambda _: False)
    assert not (tmp_path / ".map").exists()
    assert programs.set_up([demo], tmp_path, lambda _: True)
    assert (tmp_path / ".map/db").read_text() == "init 1\n"
    assert programs.set_up([demo], tmp_path, None)


def test_doctor_is_not_happy_until_the_setup_ran(bin, tmp_path, capsys):
    (tmp_path / "apm.yml").write_text("name: x\ntargets: [claude]\ndependencies:\n  mcp:\n    - name: codegraph\n      registry: false\n")
    version = next(p for p in load_packs() if p.id == "codegraph").version
    bin("codegraph", f'[ "$1" = --version ] && echo {version} && exit; mkdir .codegraph; touch .codegraph/codegraph.db')
    with pytest.raises(SystemExit):
        cli.main(["doctor", str(tmp_path)])
    assert "codegraph init --local-only" in capsys.readouterr().out
    assert cli.main(["doctor", str(tmp_path), "--yes"]) == 0
    assert "Everything is ready" in capsys.readouterr().out


def test_every_need_in_the_catalog_is_complete():
    for need in programs.collect(load_packs()):
        assert need.how or need.install or need.steps
        assert not need.folder or (need.built and need.steps)
