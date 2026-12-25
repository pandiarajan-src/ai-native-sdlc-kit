"""The skill document-learnings and the hook learnings, run as an agent would run them."""
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, timedelta

import pytest

from aisdlc.hub import HUB, load_mine

SKILL = HUB / "my/skills/document-learnings"
GIT = ["git", "-c", "user.name=T", "-c", "user.email=t@example.com"]


def lesson(id="L-20261225-time-zone", **changes):
    fields = {"When": "dates", "Mistake": "server time", "Do": "customer time", "Found by": "human", "Evidence": "REQ-1",
              "Seen": "1", "Last": date.today().isoformat(), "State": "confirmed", **changes}
    return f"## {id}\n\n" + "".join(f"- **{name}:** {value}\n" for name, value in fields.items()) + "\n"


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", tmp_path], check=True)
    subprocess.run([*GIT, "commit", "-q", "--allow-empty", "-m", "start"], cwd=tmp_path, check=True)
    (tmp_path / "docs/learnings").mkdir(parents=True)
    (tmp_path / "src").mkdir()
    return tmp_path


def learnings(repo, *args):
    done = subprocess.run([sys.executable, SKILL / "scripts/learnings.py", *args], cwd=repo / "src", capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def hook(repo, when, session="s1", **event):
    done = subprocess.run([sys.executable, HUB / "my/hooks/learnings/remind.py", when], cwd=repo, capture_output=True, text=True,
                          input=json.dumps(event or {"session_id": session, "transcript_path": f"/t/{session}.jsonl"}), check=True)
    assert done.stderr == ""
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout else ""


def later(repo):
    """Move the notes of the hook a minute into the past, so the order of events is certain."""
    for path in (repo / ".git/aisdlc-learnings").iterdir():
        os.utime(path, (path.stat().st_atime - 60, path.stat().st_mtime - 60))


def test_the_example_in_the_skill_is_a_good_lesson(repo):
    example = re.search(r"```markdown\n(.*?)```", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.S)[1]
    example = re.sub(r"(\*\*Last:\*\*) .*", rf"\1 {date.today()}", example)
    (repo / "docs/learnings/developer.md").write_text("# Lessons\n\n" + example)
    assert learnings(repo, "check") == (0, "The lessons are in order.\n")


@pytest.mark.parametrize("name, text, message", [
    ("shared", lesson(Do=""), "missing Do"),
    ("shared", lesson(State="approved"), "State must be one of"),
    ("shared", lesson(Last="yesterday"), "Last a date"),
    ("shared", lesson("Time zones"), "the title must look like"),
    ("shared", lesson() * 2, "also in shared.md"),
    ("shared", "".join(lesson(f"L-20261225-n{n}") for n in range(21)), "21 lessons, the limit is 20"),
    ("developers", lesson(), "no agent reads this file")])
def test_mistakes_in_the_files_are_found(repo, name, text, message):
    (repo / f"docs/learnings/{name}.md").write_text(text)
    code, output = learnings(repo, "done")
    assert code == 1 and message in output and "reviewed" not in output


def test_what_is_due_for_a_clean_up(repo):
    old = (date.today() - timedelta(days=91)).isoformat()
    text = lesson("L-20261225-often", Seen=3) + lesson("L-20261225-old", Last=old) + lesson()
    (repo / "docs/learnings/quality.md").write_text(text)
    (repo / "docs/learnings/archive.md").write_text(lesson("L-20260101-gone", Last=old, Seen=5))
    code, output = learnings(repo, "check")
    assert code == 0 and "L-20261225-often: seen 3 times" in output and "L-20261225-old: not used since" in output
    assert output.count("\n- ") == 2


def test_wrong_words_show_the_help(repo):
    code, output = learnings(repo, "finish")
    assert code == 2 and "done --earlier" in output


def test_a_session_without_a_review_is_shown_next_time(repo):
    assert hook(repo, "start") == ""
    (repo / "a.py").write_text("x")
    hook(repo, "end")
    hook(repo, "end")  # both harnesses may run it
    text = hook(repo, "start", "s2")
    assert "not reviewed for lessons: 1" in text and "branch main, session s1, transcript /t/s1.jsonl" in text
    assert learnings(repo, "done", "--earlier")[0] == 0
    assert hook(repo, "start", "s3") == ""
    assert subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout == "?? a.py\n"


def test_no_reminder_without_a_change_or_after_a_review(repo):
    (repo / "a.py").write_text("x")  # was open before the session started
    hook(repo, "start")
    hook(repo, "end")
    hook(repo, "start", "s2")
    later(repo)
    (repo / "a.py").write_text("y")
    assert learnings(repo, "done")[0] == 0
    hook(repo, "end", "s2")
    assert hook(repo, "start", "s3") == ""


def test_editing_an_open_file_and_committing_count_as_changes(repo):
    (repo / "a.py").write_text("x")
    hook(repo, "start")
    time.sleep(0.05)
    (repo / "a.py").write_text("y")
    hook(repo, "end")
    hook(repo, "start", "s2")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", "more"], cwd=repo, check=True)
    hook(repo, "end", "s2")
    assert "lessons: 2" in hook(repo, "start", "s3")


def test_a_resumed_session_is_not_pending(repo):
    hook(repo, "start")
    (repo / "a.py").write_text("x")
    hook(repo, "end")
    assert hook(repo, "start") == ""
    hook(repo, "end")
    assert "lessons: 1" in hook(repo, "start", "s2")


def test_copilot_input_and_old_markers(repo):
    hook(repo, "start", sessionId="c1", cwd=str(repo), source="new")
    (repo / "a.py").write_text("x")
    hook(repo, "end", sessionId="c1", cwd=str(repo), reason="complete")
    text = hook(repo, "start", "s2")
    assert "session c1" in text and "transcript" not in text
    month = time.time() - 31 * 86400
    os.utime(repo / ".git/aisdlc-learnings/pending-c1.json", (month, month))
    assert hook(repo, "start", "s3") == ""


def test_start_points_to_the_lessons_and_needs_a_repository(repo, tmp_path_factory):
    (repo / "docs/learnings/shared.md").write_text(lesson())
    assert "Read shared.md and the file of your role" in hook(repo / "src", "start")
    assert hook(tmp_path_factory.mktemp("plain"), "start") == ""


def test_every_role_agent_learns():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    agents = [item for item in load_mine() if item.agents]
    assert len(agents) >= 5
    for agent in agents:
        assert {"my/skills/document-learnings", "my/hooks/learnings"} <= set(agent.uses)
        assert agent.name in text or f"{agent.name.removesuffix('-agent')}.md" in text
