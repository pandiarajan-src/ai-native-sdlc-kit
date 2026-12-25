"""The runner of the autonomous-product-owner, with a pretend Copilot that finishes, lies, crashes or gets stuck."""
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import date

import pytest

from aisdlc.hub import HUB, load_mine

SCRIPT = HUB / "my/skills/autonomous-run/scripts/run.py"
GOAL = "Approvers can export the invoice list as CSV"
ID = f"REQ-{date.today():%Y%m%d}-approvers-export-invoice-list"

# Does one step of the plan per session, and writes down how it was called.
PRETEND = r'''
import json, os, re, subprocess, sys, time
from pathlib import Path
here = Path(__file__).parent
plan = json.loads((here / "plan.json").read_text())
calls = json.loads((here / "calls.json").read_text())
step = plan[min(len(calls), len(plan) - 1)]
calls.append({"args": sys.argv[1:], "wait": os.environ.get("COPILOT_TASK_WAIT_TIMEOUT_SECONDS")})
(here / "calls.json").write_text(json.dumps(calls))
prompt = sys.argv[sys.argv.index("-p") + 1]
folder = Path("docs/requirements") / re.search(r"REQ-[\w-]+", prompt)[0]
tracker = folder / "status.md"

def commit():
    subprocess.run(["git", "add", "-A"], check=True)
    subprocess.run(["git", "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-qm", "work"], check=True)

def summary(result):
    parts = ("What was built", "How to check it yourself", "Important decisions", "Proof", "Left for you")
    (folder / "summary.md").write_text(f"# Summary\n\nResult: {result}\n\n" + "".join(f"## {p}\n\ntext\n\n" for p in parts))

if step == "limit":
    sys.exit("You've hit your weekly rate limit.")
if step == "signed out":
    sys.exit("To authenticate, start 'copilot' and run the '/login' command")
if step == "crash":
    sys.exit("Segmentation fault")
if step == "hang":
    time.sleep(60)
if step == "tamper":
    (folder / "mandate.md").write_text("Goal: something else")
if step == "phase":
    tracker.write_text(tracker.read_text().replace("not started", "approved", 1)); summary("running"); commit()
if step in ("lie", "finish"):
    summary("finished")
if step == "finish":
    text = tracker.read_text().replace("not started", "approved").replace("State: new", "State: completed")
    tracker.write_text(text)
    (folder / "units.md").write_text("| U-01 | x | AC-01.1 | none | done |\n")
    (folder / "test-report.md").write_text("| AC-01.1 | test_x | passed |\n| NFR-01 | 5 s | 1 s | here | passed |\n")
    commit()
if step == "gaps":
    tracker.write_text(tracker.read_text().replace("not started", "in review")); summary("finished with gaps"); commit()
'''


@pytest.fixture
def runner(monkeypatch):
    spec = importlib.util.spec_from_file_location("autonomous_run", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.slept = []
    monkeypatch.setattr(module, "pause", module.slept.append)
    return module


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo, tools = tmp_path / "repo", tmp_path / "tools"
    (repo / ".github/agents").mkdir(parents=True)
    tools.mkdir()
    (repo / ".github/agents/autonomous-product-owner.agent.md").write_text("x")
    for command in (["init", "-q", "-b", "main"], ["config", "user.name", "Dana"], ["config", "user.email", "d@example.com"],
                    ["add", "."], ["commit", "-qm", "start"]):
        subprocess.run(["git", *command], cwd=repo, check=True)
    (tools / "pretend.py").write_text(PRETEND)
    (tools / "calls.json").write_text("[]")
    if os.name == "nt":
        (tools / "copilot.cmd").write_text(f'@"{sys.executable}" "{tools / "pretend.py"}" %*\n')
    else:
        (tools / "copilot").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tools / "pretend.py"}" "$@"\n')
        (tools / "copilot").chmod(0o755)
    monkeypatch.setenv("PATH", str(tools), prepend=os.pathsep)
    monkeypatch.chdir(repo)
    return repo


def plan(repo, *steps):
    (repo.parent / "tools/plan.json").write_text(json.dumps(steps))
    (repo.parent / "tools/calls.json").write_text("[]")


def calls(repo):
    return json.loads((repo.parent / "tools/calls.json").read_text())


def prompt(call):
    return call["args"][call["args"].index("-p") + 1]


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def test_runs_until_finished_and_then_stops(runner, repo, capsys):
    plan(repo, "phase", "phase", "finish", "phase")
    assert runner.main([GOAL, "--budget", "300", "--done", "It opens in Excel", "--never", "Change prices", "--yes"]) == 0
    assert len(calls(repo)) == 3
    assert git("branch", "--show-current") == f"autonomous/{ID}"
    assert git("status", "--porcelain") == ""
    mandate = (repo / f"docs/requirements/{ID}/mandate.md").read_text()
    for part in (GOAL, "It opens in Excel", "- Change prices", "Given by: Dana", ID):
        assert part in mandate
    args = calls(repo)[0]["args"]
    assert args[args.index("--agent") + 1] == "autonomous-product-owner"
    assert args[args.index("--max-ai-credits") + 1] == "50"
    assert "shell(git push)" in args and "--autopilot" in args and "--allow-all-paths" not in args
    assert int(calls(repo)[0]["wait"]) > 14000
    assert "Finished." in capsys.readouterr().out
    # Once finished, the same requirement does not start again.
    assert runner.main([ID, "--budget", "300", "--yes"]) == 0
    assert len(calls(repo)) == 3


def test_finished_is_not_believed_without_proof(runner, repo, capsys):
    plan(repo, "lie", "finish")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 0
    second = prompt(calls(repo)[1])
    assert "not true yet" in second and "Quality is 'not started'" in second and "not committed" in second
    assert "Not finished yet" in capsys.readouterr().out


def test_the_check_of_the_person_decides(runner, repo):
    plan(repo, "finish")
    failing = f'"{sys.executable}" -c "raise SystemExit(1)"'
    assert runner.main([GOAL, "--budget", "300", "--check", failing, "--yes"]) == 1
    assert "check command of the person failed" in prompt(calls(repo)[1])
    assert runner.main([ID, "--budget", "300", "--check", f'"{sys.executable}" -c "pass"', "--yes"]) == 0


def test_gaps_end_the_run_too(runner, repo, capsys):
    plan(repo, "phase", "gaps")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 3
    assert "Finished with gaps" in capsys.readouterr().out


def test_goes_on_after_a_crash_and_stops_when_it_never_starts(runner, repo, capsys):
    plan(repo, "phase", "crash", "phase", "crash")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 1
    assert len(calls(repo)) == 5
    assert "Segmentation fault" in capsys.readouterr().out


def test_stops_when_stuck(runner, repo, monkeypatch, capsys):
    monkeypatch.setattr(runner, "QUICK", 0)
    plan(repo, "nothing")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 1
    assert len(calls(repo)) == 3 and "No progress" in capsys.readouterr().out


def test_waits_for_a_usage_limit_without_using_up_a_session(runner, repo):
    plan(repo, "limit", "limit", "finish")
    assert runner.main([GOAL, "--budget", "30", "--yes"]) == 0  # the budget is enough for one session
    assert [round(seconds) for seconds in runner.slept] == [600, 1200]


def test_signed_out_stops_at_once(runner, repo, capsys):
    plan(repo, "signed out")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 1
    assert len(calls(repo)) == 1 and "not signed in" in capsys.readouterr().out


def test_time_and_budget_are_hard_limits_and_the_run_can_go_on(runner, repo, capsys):
    plan(repo, "hang")
    assert runner.main([GOAL, "--budget", "300", "--hours", "0.0005", "--yes"]) == 1
    assert "hours are over" in capsys.readouterr().out
    plan(repo, "phase")
    assert runner.main([ID, "--budget", "70", "--yes"]) == 1
    assert len(calls(repo)) == 2 and "All 2 sessions" in capsys.readouterr().out
    subprocess.run(["git", "switch", "-q", "main"], check=True)
    plan(repo, "finish")
    assert runner.main([ID, "--budget", "70", "--yes"]) == 0


def test_the_mandate_cannot_be_changed_by_an_agent(runner, repo, capsys):
    plan(repo, "tamper", "finish")
    assert runner.main([GOAL, "--budget", "300", "--yes"]) == 0
    assert GOAL in (repo / f"docs/requirements/{ID}/mandate.md").read_text()
    assert "mandate.md was changed" in capsys.readouterr().out


@pytest.mark.parametrize("args, message", [
    ([GOAL, "--budget", "10", "--yes"], "at least 30"),
    (["Export", "--budget", "100", "--yes"], "--name"),
    ([GOAL, "--budget", "100", "--name", "../x", "--yes"], "small letters"),
    (["REQ-20260101-nothing-here", "--budget", "100", "--yes"], "Check the ID"),
    ([GOAL, "--budget", "100"], "Add --yes"),
    ([GOAL, "--budget", "100", "--tool", "claude", "--yes"], "claude")])
def test_what_stops_a_start_is_explained(runner, repo, monkeypatch, args, message):
    monkeypatch.setattr(runner.sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(runner.Problem, match=re.escape(message)):
        runner.main(args)
    assert git("branch", "--show-current") == "main" and git("status", "--porcelain") == ""


def test_open_work_is_kept_apart(runner, repo):
    plan(repo, "finish")
    (repo / "mine.txt").write_text("x")
    with pytest.raises(runner.Problem, match="not committed"):
        runner.main([GOAL, "--budget", "300", "--yes"])
    assert calls(repo) == []


def test_command_for_claude(runner):
    args = runner.parse([GOAL, "--budget", "12", "--tool", "claude"])
    parts, env = runner.command(args, "claude", "go", args.budget / args.sessions, 100)
    assert parts[parts.index("--max-budget-usd") + 1] == "2.00" and parts[-2:] == ["-p", "go"]
    assert parts[parts.index("--permission-prompts") + 1] == "none" and "Bash(git push *)" in parts
    assert env["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] == "100000"


def test_templates_and_agent_fit_the_runner(runner):
    summary = (SCRIPT.parent.parent / "templates/summary.md").read_text(encoding="utf-8")
    assert all(f"## {title}\n" in summary for title in runner.SECTIONS)
    tracker = HUB / "my/skills/delivery-docs/templates"
    assert list(runner.phases(tracker)) == list(runner.PHASES)
    owner = next(item for item in load_mine() if item.name == runner.AGENT)
    others = {item.id for item in load_mine() if item.agents and item.name != owner.name}
    assert others | {"my/skills/autonomous-run"} <= set(owner.uses)
