import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from aisdlc import cli, clashes
from aisdlc.hub import HUB, HubError, Item, load_mine, load_packs
from aisdlc.target import HARNESSES, Target, run_apm


def pack(id, skills, agents=()):
    return Item(id=id, name=id.title(), skills=list(skills), agents=list(agents), git=f"https://github.com/x/{id}.git", ref="abc")


@pytest.fixture
def hub(tmp_path, monkeypatch):
    """A hub with two own skills and one own agent, and no vendor packs, so APM works offline."""
    root = tmp_path / "hub"
    for name in ("api-review", "notes"):
        (root / "my/skills" / name).mkdir(parents=True)
        (root / f"my/skills/{name}/SKILL.md").write_text(f"---\nname: {name}\ndescription: from hub\n---\nhub\n")
    (root / "my/agents").mkdir()
    (root / "my/agents/reviewer.md").write_text("---\nname: reviewer\ndescription: from hub\n---\nhub\n")
    (root / "my/agents/README.md").write_text("# not an agent\n")
    monkeypatch.setattr(cli, "load_packs", lambda: [])
    monkeypatch.setattr(cli, "load_mine", lambda: load_mine(root))
    return root


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "Payments API"
    path.mkdir()
    subprocess.run(["git", "init", "-q", path], check=True)
    return path


def manifest(repo: Path) -> dict:
    return YAML(typ="safe").load((repo / "apm.yml").read_text())


def answer(monkeypatch, *replies):
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)


# --- catalog ---

def test_catalog_is_consistent():
    packs = load_packs()
    assert len(packs) == 10
    assert all(len(p.ref) == 40 and bool(p.skills) != bool(p.server) for p in packs)
    assert clashes.find(packs, {}, {}) == []


# --- clashes ---

def test_losing_pack_keeps_its_other_skills():
    a, b = pack("a", ["tdd", "plan"]), pack("b", ["TDD", "ship"])
    chosen, left_out, choices = clashes.resolve([a, b], {}, lambda *_: "a")
    assert chosen == [a, b]
    assert left_out == {"b": {"TDD"}}
    assert choices == {"skill:tdd": "a"}


def test_pack_is_dropped_when_an_agent_or_its_only_skill_loses():
    a, b, c = pack("a", ["x"], ["rev"]), pack("b", ["y"], ["rev"]), pack("c", ["x"])
    chosen, _, _ = clashes.resolve([a, b, c], {}, lambda *_: "a")
    assert chosen == [a]


def test_repo_file_cannot_lose():
    with pytest.raises(HubError):
        clashes.resolve([pack("a", ["x"])], {"skill": {"x"}}, lambda *_: "a")


# --- menu ---

def test_parse_numbers():
    assert cli.parse_numbers("1, 3 5-7", 9) == {1, 3, 5, 6, 7}
    for bad in ("0", "10", "3-1", "x", "-2"):
        with pytest.raises(ValueError):
            cli.parse_numbers(bad, 9)


@pytest.mark.parametrize("key", ["", "a", "A"])
def test_menu_installs_only_what_is_ticked(hub, repo, monkeypatch, key):
    answer(monkeypatch, "99", "1", key, "y")
    assert cli.main(["deploy", "claude", str(repo)]) == 0
    assert [p.name for p in (repo / ".claude/skills").iterdir()] == ["api-review"]
    assert not (repo / ".claude/agents").exists()


@pytest.mark.parametrize("replies", [("q",), ("1", "", "n")])
def test_cancel_changes_nothing(hub, repo, monkeypatch, replies):
    answer(monkeypatch, *replies)
    assert cli.main(["deploy", "claude", str(repo)]) == 130
    assert [p.name for p in repo.iterdir()] == [".git"]


# --- deploy, with the real APM ---

@pytest.mark.parametrize("harness, skill, agent", [
    ("claude", ".claude/skills/notes/SKILL.md", ".claude/agents/reviewer.md"),
    ("github-copilot", ".github/skills/notes/SKILL.md", ".github/agents/reviewer.agent.md"),
])
def test_deploy_add_then_remove(hub, repo, harness, skill, agent):
    assert cli.main(["deploy", harness, str(repo), "--add", "my/skills/notes", "--add", "my/agents/reviewer"]) == 0
    assert (repo / skill).exists() and (repo / agent).exists()
    assert manifest(repo)["executables"] == {}
    assert cli.main(["deploy", harness, str(repo), "--remove", "my/agents/reviewer"]) == 0
    assert (repo / skill).exists() and not (repo / agent).exists()


def test_only_the_chosen_harness_is_written(hub, repo, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    assert cli.main(["deploy", "github-copilot", str(repo), "--add", "my/skills/notes"]) == 0
    assert (repo / ".github/skills/notes/SKILL.md").exists()
    assert not (repo / ".claude").exists()


def test_private_copies_are_not_a_clash(hub, repo):
    own = repo / ".claude/skills/notes/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: notes\ndescription: private\n---\n")
    (repo / ".git/info/exclude").write_text("/.claude/skills/notes/\n")
    assert cli.main(["deploy", "github-copilot", str(repo), "--add", "my/skills/notes"]) == 0


def test_both_harnesses_then_hub_update(hub, repo):
    for harness in HARNESSES:
        assert cli.main(["deploy", harness, str(repo), "--add", "my/skills/notes"]) == 0
    (hub / "my/skills/notes/SKILL.md").write_text("---\nname: notes\ndescription: v2\n---\n")
    assert cli.main(["deploy", "claude", str(repo), "--yes"]) == 0
    for folder in (".claude", ".github"):
        assert "v2" in (repo / folder / "skills/notes/SKILL.md").read_text()


def skills(repo, folder):
    return sorted(p.name for p in (repo / folder / "skills").glob("*"))


def test_each_harness_has_its_own_choice(hub, repo, capsys):
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 0
    assert cli.main(["deploy", "github-copilot", str(repo), "--add", "my/skills/api-review"]) == 0
    assert "Not touched, installed for claude: notes" in capsys.readouterr().out
    assert (skills(repo, ".claude"), skills(repo, ".github")) == (["notes"], ["api-review"])
    # Removing a shared skill from one harness leaves the other one alone.
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/api-review"]) == 0
    assert cli.main(["deploy", "github-copilot", str(repo), "--remove", "my/skills/api-review"]) == 0
    assert (skills(repo, ".claude"), skills(repo, ".github")) == (["api-review", "notes"], [])


def test_manifest_from_the_first_version_still_works(hub, repo):
    """It had no targets per entry, and Copilot skills were in .agents/skills."""
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 0
    text = (repo / "apm.yml").read_text().replace("      targets:\n        - claude\n", "").replace("  - claude\n", "  - claude\n  - copilot\n")
    (repo / "apm.yml").write_text(text)
    assert "targets" not in manifest(repo)["dependencies"]["apm"][0]
    run_apm(repo, "install", "--no-frozen")
    assert skills(repo, ".agents") == ["notes"]
    assert cli.main(["deploy", "github-copilot", str(repo), "--yes"]) == 0
    assert (skills(repo, ".claude"), skills(repo, ".github"), skills(repo, ".agents")) == (["notes"], ["notes"], [])


@pytest.mark.parametrize("reply, left", [("y", []), ("", ["notes"])])
@pytest.mark.parametrize("harness", HARNESSES)
def test_leftovers_that_git_hides(hub, repo, monkeypatch, capsys, harness, reply, left):
    """Git skips ignored files when it cleans, so skills of an earlier run stay behind."""
    (repo / ".git/info/exclude").write_text(".claude/\n")
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 0
    assert "hides .claude/skills and .claude/agents" in capsys.readouterr().out
    subprocess.run(["git", "-C", repo, "clean", "-fdq"], check=True)
    assert skills(repo, ".claude") == ["notes"]
    answer(monkeypatch, "1", "a", reply, "y")
    assert cli.main(["deploy", harness, str(repo)]) == 0
    folder = HARNESSES[harness][1].split("/")[0]
    assert "api-review" in skills(repo, folder)
    assert [s for s in skills(repo, ".claude") if s == "notes"] == left
    assert (repo / ".claude").exists() == bool(left or harness == "claude")


def test_leftovers_come_back_when_the_install_fails(hub, repo, monkeypatch):
    own = repo / ".claude/skills/notes/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: notes\ndescription: old\n---\n")

    def fail(*_, **__):
        raise HubError("no network")
    monkeypatch.setattr("aisdlc.target.run_apm", fail)
    answer(monkeypatch, "1", "a", "y", "y")
    assert cli.main(["deploy", "claude", str(repo)]) == 1
    assert "old" in own.read_text() and not (repo / "apm.yml").exists()


def test_skills_the_team_committed_are_not_leftovers(hub, repo):
    own = repo / ".claude/skills/notes/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: notes\ndescription: team\n---\n")
    subprocess.run(["git", "-C", repo, "add", "."], check=True)
    assert Target(repo).leftovers(load_mine(hub)) == []


def test_download_cache_is_deleted_unless_the_repo_uses_apm_itself(hub, repo):
    command = ["deploy", "claude", str(repo), "--add", "my/skills/notes"]
    assert cli.main(command) == 0
    assert not (repo / "apm_modules").exists()
    package = repo / "packages/ours/.apm/agents"
    package.mkdir(parents=True)
    (package / "ours.agent.md").write_text("---\nname: ours\ndescription: x\n---\n")
    (repo / "packages/ours/apm.yml").write_text("name: ours\nversion: 1.0.0\n")
    (repo / "apm.yml").write_text((repo / "apm.yml").read_text() + "    - path: ./packages/ours\n")
    assert cli.main(command) == 0
    assert (repo / "apm_modules").exists() and (repo / ".claude/agents/ours.md").exists()


def test_launcher_runs_from_any_folder(tmp_path):
    result = subprocess.run([sys.executable, HUB / "aisdlc.py", "deploy", "--help"], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0 and "github-copilot" in result.stdout


def test_not_a_git_repository_warns_and_continues(hub, tmp_path, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert cli.main(["deploy", "claude", str(plain), "--add", "my/skills/notes"]) == 0
    assert "not a git repository" in capsys.readouterr().out
    assert (plain / ".claude/skills/notes/SKILL.md").exists()


def test_file_already_in_repo_is_kept(hub, repo, capsys):
    own = repo / ".claude/skills/notes/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: notes\ndescription: team version\n---\n")
    command = ["deploy", "claude", str(repo), "--add", "my/skills/notes", "--add", "my/skills/api-review"]
    assert cli.main(command) == 1
    assert "--keep notes=repo" in capsys.readouterr().err
    assert not (repo / "apm.yml").exists()
    assert cli.main([*command, "--keep", "notes=repo"]) == 0
    assert "team version" in own.read_text()
    assert (repo / ".claude/skills/api-review/SKILL.md").exists()


def test_existing_manifest_is_preserved(hub, repo):
    (repo / "apm.yml").write_text("# our notes\nname: ours\nversion: 2.0.0\ntarget: copilot\ndependencies:\n  mcp: []\n")
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 0
    data = manifest(repo)
    assert "# our notes" in (repo / "apm.yml").read_text()
    assert data["name"] == "ours" and data["targets"] == ["copilot", "claude"] and data["dependencies"]["mcp"] == []


def test_failed_install_is_undone(hub, repo, monkeypatch):
    def fail(*_, **__):
        raise HubError("no network")
    monkeypatch.setattr("aisdlc.target.run_apm", fail)
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 1
    assert [p.name for p in repo.iterdir()] == [".git"]


def test_dry_run_changes_nothing(hub, repo):
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes", "--dry-run"]) == 0
    assert [p.name for p in repo.iterdir()] == [".git"]


# --- packs that an own agent needs ---

@pytest.fixture
def needy(hub):
    (hub / "my/agents/reviewer.md").write_text(
        '---\nname: reviewer\ndescription: x\nmetadata:\n  needs: "my/skills/notes, my/skills/api-review"\n---\nhub\n')
    return hub


@pytest.mark.parametrize("reply, skills", [("", {"notes", "api-review"}), ("n", {"notes"})])
def test_menu_offers_what_an_agent_needs(needy, repo, monkeypatch, capsys, reply, skills):
    answer(monkeypatch, "2 3", "", reply, "y")
    assert cli.main(["deploy", "claude", str(repo)]) == 0
    assert "reviewer will not work well without: api-review." in capsys.readouterr().out
    assert {p.name for p in (repo / ".claude/skills").iterdir()} == skills


def test_an_agent_brings_what_its_agents_need(needy, repo, monkeypatch):
    (needy / "my/agents/boss.md").write_text('---\nname: boss\ndescription: x\nmetadata:\n  needs: "my/agents/reviewer"\n---\n')
    monkeypatch.setattr(cli, "yes_or_no", lambda question: True)
    items = load_mine(needy)
    assert cli.add_needed(items, {"my/agents/boss"}, True) == {"my/agents/boss", "my/agents/reviewer", "my/skills/notes", "my/skills/api-review"}


@pytest.mark.parametrize("harness", HARNESSES)
def test_without_the_menu_it_only_warns(needy, repo, capsys, harness):
    command = ["deploy", harness, str(repo), "--add", "my/agents/reviewer"]
    assert cli.main(command) == 0
    assert "--add my/skills/notes --add my/skills/api-review" in capsys.readouterr().out
    assert cli.main([*command, "--add", "my/skills/notes", "--add", "my/skills/api-review"]) == 0
    assert "will not work well" not in capsys.readouterr().out
    agents_dir, suffix = HARNESSES[harness][3:]
    assert (repo / agents_dir / f"reviewer{suffix}").read_text() == (needy / "my/agents/reviewer.md").read_text()


def test_mistakes_in_an_agent_file_are_explained(needy, repo, capsys):
    agent = needy / "my/agents/reviewer.md"
    agent.write_text(agent.read_text().replace("my/skills/notes", "ponytale"))
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/agents/reviewer"]) == 1
    assert "not in the hub: ponytale" in capsys.readouterr().err
    agent.write_text("---\nname: reviewer\ndescription: Role: reviewer\n---\n")
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/skills/notes"]) == 1
    assert "top of reviewer.md" in capsys.readouterr().err


# --- the agents in this hub ---

def skills_of(agent: Item) -> set[str]:
    """The skills in the table under "## Skills" of an agent file."""
    section = agent.source.read_text(encoding="utf-8").split("\n## Skills\n")[1].split("\n## ")[0]
    return set(re.findall(r"^\| `([^`]+)`", section, re.MULTILINE))


def test_agents_name_only_skills_from_the_packs_they_need():
    items = load_packs() + load_mine()
    assert clashes.find(items, {}, {}) == []
    by_id = {item.id: item for item in items}
    agents = [item for item in items if item.mine and item.agents]
    assert {f"{role}-agent" for role in ("product", "design", "architect", "developer", "quality")} <= {a.name for a in agents}
    for agent in agents:
        assert skills_of(agent), f"{agent.name} names no skills"
        assert skills_of(agent) <= {skill for id in agent.uses for skill in by_id[id].skills}
        assert len(agent.source.read_text(encoding="utf-8")) < 30_000  # the most that Copilot accepts


# --- a pack that is a tool instead of skills ---

@pytest.fixture
def tool(hub, monkeypatch):
    found = next(p for p in load_packs() if p.id == "codegraph")
    monkeypatch.setattr(cli, "load_packs", lambda: [found])
    return found


def servers(repo):
    return json.loads((repo / ".mcp.json").read_text())["mcpServers"]


@pytest.mark.parametrize("harness", HARNESSES)
def test_tool_is_connected_and_removed(tool, repo, harness, capsys):
    (repo / ".mcp.json").write_text('{"mcpServers": {"ours": {"type": "stdio", "command": "x", "args": []}}}')
    assert cli.main(["deploy", harness, str(repo), "--add", "codegraph", "--add", "my/skills/notes"]) == 0
    assert "CodeGraph connected in .mcp.json" in capsys.readouterr().out
    assert servers(repo)["codegraph"] == {"type": "stdio", **tool.server}
    assert cli.main(["deploy", harness, str(repo), "--yes"]) == 0
    assert cli.main(["deploy", harness, str(repo), "--remove", "codegraph"]) == 0
    assert list(servers(repo)) == ["ours"]
    assert "mcp" not in manifest(repo)["dependencies"]


def test_tool_stays_until_no_harness_wants_it(tool, repo):
    for harness in HARNESSES:
        assert cli.main(["deploy", harness, str(repo), "--add", "codegraph"]) == 0
    assert manifest(repo)["dependencies"]["mcp"][0]["targets"] == ["claude", "copilot"]
    assert cli.main(["deploy", "claude", str(repo), "--remove", "codegraph"]) == 0
    assert "codegraph" in servers(repo)
    assert cli.main(["deploy", "github-copilot", str(repo), "--remove", "codegraph"]) == 0
    assert not (repo / ".mcp.json").exists() or not servers(repo)


def test_servers_of_the_repo_in_apm_yml_are_kept(tool, repo):
    own = "- name: ours\n      registry: false\n      transport: stdio\n      command: x\n      args: []\n"
    (repo / "apm.yml").write_text(f"name: ours\nversion: 1.0.0\ndependencies:\n  mcp:\n    {own}")
    assert cli.main(["deploy", "claude", str(repo), "--add", "codegraph"]) == 0
    assert sorted(servers(repo)) == ["codegraph", "ours"]
    assert cli.main(["deploy", "claude", str(repo), "--remove", "codegraph"]) == 0
    assert list(servers(repo)) == ["ours"]


def test_tool_that_the_team_set_up_itself_is_not_replaced(tool, repo, capsys):
    text = '{"mcpServers": {"codegraph": {"type": "stdio", "command": "team", "args": []}}}'
    (repo / ".mcp.json").write_text(text)
    assert cli.main(["deploy", "claude", str(repo), "--add", "codegraph", "--add", "my/skills/notes"]) == 1
    assert "already has its own entry for codegraph" in capsys.readouterr().err
    assert (repo / ".mcp.json").read_text() == text
    assert sorted(p.name for p in repo.iterdir()) == [".git", ".mcp.json"]


def test_same_entry_without_a_record_is_taken_over(tool, repo):
    """For example after somebody deleted apm.yml and apm.lock.yaml."""
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"codegraph": {"type": "stdio", **tool.server}}}))
    assert cli.main(["deploy", "claude", str(repo), "--add", "codegraph"]) == 0


@pytest.fixture
def own(hub):
    (hub / "my/mcp").mkdir()
    (hub / "my/mcp/README.md").write_text("# not a server\n")
    (hub / "my/mcp/boards.yaml").write_text(
        'server:\n  url: https://x.test/{org}\n  headers: {Tools: "{tools}"}\nnote: Sign in.\n'
        "ask:\n  org: {question: Which org}\n  tools: {question: Which tools, default: all}\n")
    shutil.copytree(HUB / "my/hooks/session-brief", hub / "my/hooks/brief")
    return hub


def test_own_server_asks_once_and_remembers(own, repo, monkeypatch, capsys):
    answer(monkeypatch, "4", "a", "", "contoso", "", "y")  # the empty answer to the first question is asked again
    assert cli.main(["deploy", "github-copilot", str(repo)]) == 0
    assert servers(repo) == {"boards": {"type": "http", "url": "https://x.test/contoso", "headers": {"Tools": "all"}}}
    assert "boards: Sign in." in capsys.readouterr().out
    # The other harness, and another skill, do not ask again or lose the answers.
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/mcp/boards", "--add", "my/skills/notes"]) == 0
    assert cli.main(["deploy", "claude", str(repo), "--remove", "my/mcp/boards"]) == 0
    assert servers(repo)["boards"]["url"] == "https://x.test/contoso"
    assert cli.main(["deploy", "github-copilot", str(repo), "--yes", "--set", "tools=wit, work"]) == 0
    assert servers(repo)["boards"]["headers"] == {"Tools": "wit,work"}
    assert cli.main(["deploy", "github-copilot", str(repo), "--remove", "my/mcp/boards"]) == 0
    assert not (repo / ".aisdlc/choices.json").exists()


@pytest.mark.parametrize("extra, message", [
    ([], "--set org=VALUE"), (["--set", "org=https://x.test/a"], "cannot be used"), (["--set", "org=a", "--set", "typo=a"], "asks for: typo")])
def test_own_server_needs_good_answers(own, repo, capsys, extra, message):
    assert cli.main(["deploy", "claude", str(repo), "--add", "my/mcp/boards", *extra]) == 1
    assert message in capsys.readouterr().err
    assert [p.name for p in repo.iterdir()] == [".git"]


def test_own_hook_for_both_harnesses(own, repo):
    settings = repo / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text('{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo ours"}]}]}}')
    for harness in HARNESSES:
        assert cli.main(["deploy", harness, str(repo), "--add", "my/hooks/brief"]) == 0
    assert sorted(json.loads(settings.read_text())["hooks"]) == ["SessionStart", "Stop"]
    copilot = json.loads((repo / ".github/hooks/brief-hook.json").read_text())["hooks"]["sessionStart"][0]["command"]
    assert (repo / copilot.split()[1]).exists()
    # A new version of the hook arrives without another approval.
    with (own / "my/hooks/brief/brief.py").open("a") as file:
        file.write("# v2\n")
    assert cli.main(["deploy", "claude", str(repo), "--yes"]) == 0
    assert "# v2" in (repo / ".claude/hooks/brief/brief.py").read_text()
    assert cli.main(["deploy", "claude", str(repo), "--remove", "my/hooks/brief"]) == 0
    assert list(json.loads(settings.read_text())["hooks"]) == ["Stop"]
    assert (repo / ".github/hooks/brief-hook.json").exists()
    assert cli.main(["deploy", "github-copilot", str(repo), "--remove", "my/hooks/brief"]) == 0
    assert not (repo / ".github/hooks/brief-hook.json").exists()
    assert manifest(repo)["executables"] == {}


def test_learnings_hook_arrives_with_the_names_each_harness_knows(own, repo):
    shutil.copytree(HUB / "my/hooks/learnings", own / "my/hooks/learnings")
    for harness in HARNESSES:
        assert cli.main(["deploy", harness, str(repo), "--add", "my/hooks/learnings"]) == 0
    assert sorted(json.loads((repo / ".claude/settings.json").read_text())["hooks"]) == ["SessionEnd", "SessionStart"]
    copilot = json.loads((repo / ".github/hooks/learnings-hook.json").read_text())["hooks"]
    assert sorted(copilot) == ["sessionEnd", "sessionStart"]
    assert copilot["sessionEnd"][0]["command"].split(" || ")[0].endswith("remind.py end")


def test_session_brief(repo):
    script = [sys.executable, HUB / "my/hooks/session-brief/brief.py"]
    run = lambda folder: subprocess.run(script, cwd=folder, capture_output=True, text=True, check=True).stdout
    subprocess.run(["git", "-C", repo, "checkout", "-q", "-b", "main"], check=True)
    (repo / "new.txt").write_text("x")
    output = json.loads(run(repo))
    assert output["additionalContext"] == output["hookSpecificOutput"]["additionalContext"]
    for part in ("Git branch: main", "Suggest a new branch", "not committed yet: 1", "?? new.txt"):
        assert part in output["additionalContext"]
    plain = repo.parent / "plain"
    plain.mkdir()
    assert run(plain) == ""


def test_the_own_servers_and_hooks_of_this_hub_are_complete():
    items = [item for item in load_mine() if item.server or item.hook]
    assert {"my/mcp/azure-devops", "my/hooks/session-brief", "my/hooks/learnings"} <= {item.id for item in items}
    assert len({item.server_name for item in items + load_packs()}) == len(items) + len(load_packs())
    for item in items:
        assert "{" not in json.dumps(list(item.filled({name: "x" for name in item.ask}).server.values())).replace('{"', "")


def test_warns_when_git_hides_the_connection(tool, repo, capsys):
    (repo / ".gitignore").write_text(".mcp.json\n")
    assert cli.main(["deploy", "claude", str(repo), "--add", "codegraph"]) == 0
    assert "hides .mcp.json" in capsys.readouterr().out


# --- the real vendor packs ---

@pytest.mark.network
@pytest.mark.parametrize("harness", HARNESSES)
def test_all_vendor_packs_and_a_clash(hub, repo, monkeypatch, harness):
    skill = hub / "my/skills/brainstorming/SKILL.md"
    skill.parent.mkdir()
    skill.write_text("---\nname: brainstorming\ndescription: mine\n---\nmine\n")
    monkeypatch.setattr(cli, "load_packs", load_packs)
    adds = [arg for p in load_packs() for arg in ("--add", p.id)] + ["--add", "my/skills/brainstorming"]
    command = ["deploy", harness, str(repo), *adds]
    assert cli.main(command) == 1  # clash, not settled
    assert cli.main([*command, "--keep", "brainstorming=my/skills/brainstorming"]) == 0
    _, skills_dir, _, agents_dir, suffix = HARNESSES[harness]
    assert len(list((repo / skills_dir).glob("*/SKILL.md"))) == 100
    assert len(list((repo / agents_dir).glob(f"*{suffix}"))) == 17
    assert "mine" in (repo / skills_dir / "brainstorming/SKILL.md").read_text()
    # The answer is remembered, and everything still counts as installed.
    assert cli.main(["deploy", harness, str(repo), "--yes"]) == 0
    assert len(Target(repo).installed(load_packs(), harness)) == 10
    assert list(servers(repo)) == ["codegraph"]
    assert not (repo / "apm_modules").exists()


@pytest.mark.network
@pytest.mark.parametrize("harness", HARNESSES)
def test_agents_can_start_every_skill_they_name(repo, harness):
    agents = [item for item in load_mine() if item.agents]
    adds = [arg for agent in agents for id in (agent.id, *agent.uses) for arg in ("--add", id)]
    assert cli.main(["deploy", harness, str(repo), *adds]) == 0
    for skill in set().union(*map(skills_of, agents)):
        text = (repo / HARNESSES[harness][1] / skill / "SKILL.md").read_text(encoding="utf-8")
        assert "disable-model-invocation: true" not in text.split("\n---")[0], f"only a person can start {skill}"
