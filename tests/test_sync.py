import subprocess
from pathlib import Path

import pytest

from aisdlc import cli, sync
from aisdlc.hub import HUB, HubError, Item, load_packs


@pytest.fixture
def vendor(tmp_path):
    """A vendor repo. Call it to publish a file change, with a tag or without."""
    path = tmp_path / "vendor"
    subprocess.run(["git", "init", "-q", path], check=True)

    def git(*args):
        command = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                   "-c", "tag.gpgsign=false", *args]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()

    def publish(file, tag=None, annotated=False):
        (path / file).parent.mkdir(parents=True, exist_ok=True)
        with (path / file).open("a") as f:
            f.write("x\n")
        git("add", ".")
        git("commit", "-qm", file)
        if tag:
            git("tag", "-f", *(["-a", "-m", tag] if annotated else []), tag)
        return git("rev-parse", "HEAD")
    publish.url = str(path)
    return publish


def pack(vendor, ref, version="v1.9.0", **more):
    return Item(id="demo", name="Demo", skills=["a"], agents=[], git=vendor.url, ref=ref, version=version, **more)


def test_finds_the_highest_version(vendor):
    old = vendor("skills/a/SKILL.md", "v1.9.0")
    assert sync.find_update(pack(vendor, old)) is None
    vendor("skills/a/run.sh", "v1.10.0-beta.1")
    vendor("other/v2", "v2.0.0")
    new = vendor("skills/a/SKILL.md", "v1.10.0", annotated=True)
    update = sync.find_update(pack(vendor, old, skip_tags=["v2.0.0"], path="skills"))
    assert (update.new.version, update.new.ref) == ("v1.10.0", new)
    assert update.files == ["skills/a/SKILL.md", "skills/a/run.sh"]
    assert update.scripts == ["skills/a/run.sh"]


def test_tag_prefix_and_repo_without_tags(vendor):
    old = vendor("SKILL.md", "skill-v1.9.0")
    new = vendor("SKILL.md", "skill-v2.0.0")
    assert sync.find_update(pack(vendor, old, tag_prefix="skill-v")).new.version == "v2.0.0"
    by_commit = pack(vendor, old, version="2026-01-01", tag_prefix=None)
    assert sync.find_update(by_commit).new.ref == new
    assert sync.find_update(pack(vendor, new, tag_prefix=None)) is None


def test_moved_tag_is_refused(vendor):
    old = vendor("SKILL.md", "v1.9.0")
    vendor("SKILL.md", "v1.9.0")
    with pytest.raises(HubError, match="now points to another commit"):
        sync.find_update(pack(vendor, old))


def test_edit_changes_only_version_and_ref():
    text = (HUB / "catalog.yaml").read_text(encoding="utf-8")
    old = next(p for p in load_packs() if p.id == "graphify")
    new = sync.replace(old, version="v9.9.9", ref="f" * 40)
    before, after = text.splitlines(), sync.edit_catalog(text, [sync.Update(old, new)]).splitlines()
    assert [b for a, b in zip(before, after, strict=True) if a != b] == ["    version: v9.9.9", f"    ref: {'f' * 40}"]


def test_program_version_follows_the_pack():
    for pack in load_packs():
        assert "{version}" not in str(pack.needs)
        if pack.id == "openspec":
            assert pack.needs[1]["install"] == [["npm", "install", "-g", f"@fission-ai/openspec@{pack.version[1:]}"]]


@pytest.fixture
def hub(tmp_path, monkeypatch, vendor):
    """A hub with two packs from the vendor: one can update, the other has a moved tag."""
    root = tmp_path / "hub"
    root.mkdir()
    good, moved = vendor("SKILL.md", "v1.0.0"), "a" * 40
    (root / "catalog.yaml").write_text("packs:\n" + "".join(
        f"  - id: {id}\n    name: {id}\n    git: {vendor.url}\n    version: v1.0.0   # why\n    ref: {ref}\n"
        for id, ref in (("good", good), ("moved", moved))), encoding="utf-8")
    (root / "catalog.contents.json").write_text(
        f'{{"good": {{"ref": "{good}", "skills": ["a", "b"], "agents": []}}, "moved": {{"ref": "{moved}", "skills": ["c"], "agents": []}}}}')
    monkeypatch.setattr(cli, "HUB", root)
    monkeypatch.setattr(cli, "load_packs", lambda: load_packs(root))
    monkeypatch.setattr(cli, "read_contents", lambda packs, _: {p.id: {"skills": ["b", "c"], "agents": []} for p in packs})
    return root


def test_sync_updates_the_catalog_and_reports(hub, vendor, tmp_path):
    new = vendor("SKILL.md", "v1.1.0")
    report = tmp_path / "report.md"
    with pytest.raises(SystemExit):  # one pack has a problem
        cli.main(["sync", "--yes", "--report", str(report)])
    good, moved = load_packs(hub)
    assert (good.version, good.ref, good.skills) == ("v1.1.0", new, ["b", "c"])
    assert moved.version == "v1.0.0" and "# why" in Path(hub / "catalog.yaml").read_text()
    text = report.read_text()
    for part in ("| good | v1.0.0 | v1.1.0 |", "+ skill c", "- skill a", "skill `c`: good, moved", "moved: the tag v1.0.0 now points"):
        assert part in text


def test_tool_without_skills_can_update(hub, vendor, monkeypatch, tmp_path):
    file = hub / "catalog.yaml"
    file.write_text(file.read_text().split("  - id: moved")[0] + "    server: {command: demo}\n")
    monkeypatch.setattr(cli, "read_contents", lambda packs, _: {p.id: {"skills": [], "agents": []} for p in packs})
    vendor("SKILL.md", "v1.1.0")
    assert cli.main(["sync", "--yes", "--report", str(tmp_path / "report.md")]) == 0
    assert load_packs(hub)[0].version == "v1.1.0"
    assert "this pack is a program (`demo`)" in (tmp_path / "report.md").read_text()


def test_sync_without_yes_changes_nothing(hub, vendor, monkeypatch):
    vendor("SKILL.md", "v1.1.0")
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False, raising=False)
    before = (hub / "catalog.yaml").read_text()
    with pytest.raises(SystemExit):
        cli.main(["sync"])
    assert (hub / "catalog.yaml").read_text() == before
