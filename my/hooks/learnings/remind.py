"""Remind the agent of the lessons in docs/learnings, and of sessions that ended without looking for new ones.

A session that is ending cannot do any more work. So `end` only leaves a marker, and `start` shows it next time.
The notes are in .git/aisdlc-learnings, so they stay on this machine. The skill document-learnings writes `reviewed`.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

KEEP_DAYS = 30


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return result.stdout if result.returncode == 0 else ""


def state():
    """Changes when a commit is made or a file is edited."""
    status = git("status", "--porcelain", "-z", "-uall")
    times = [os.stat(line[3:]).st_mtime_ns for line in status.split("\0")[:500] if os.path.exists(line[3:])]
    return hashlib.sha256(f"{git('rev-parse', 'HEAD')}{status}{times}".encode()).hexdigest()


def start(notes, name):
    for old in notes.iterdir():
        if time.time() - old.stat().st_mtime > KEEP_DAYS * 86400:
            old.unlink()
    (notes / f"pending-{name}.json").unlink(missing_ok=True)  # this session goes on, so it can still be reviewed
    begin = notes / f"start-{name}"
    if not begin.exists():
        begin.write_text(state())

    lines = []
    if any(Path("docs/learnings").glob("*.md")):
        lines.append("Lessons from earlier mistakes are in docs/learnings. Read shared.md and the file of your role "
                     "before the work. The skill document-learnings explains how to use and add them.")
    pending = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(notes.glob("pending-*.json"))]
    pending.sort(key=lambda one: one["ended"], reverse=True)
    if pending:
        lines.append(f"Earlier sessions that changed files and were not reviewed for lessons: {len(pending)}")
        lines += [f"- ended {one['ended']}, branch {one['branch']}, session {one['session']}"
                  + (f", transcript {one['transcript']}" if one["transcript"] else "") for one in pending[:5]]
        lines.append("After the user's own request is done, offer once to review them with document-learnings.")
    if lines:
        text = "\n".join(lines)
        # Copilot reads the first field, Claude the second.
        print(json.dumps({"additionalContext": text,
                          "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))


def end(notes, name, event):
    begin, reviewed = notes / f"start-{name}", notes / "reviewed"
    if not begin.exists():
        return
    # Without a change there is little to learn, and a session that was reviewed needs no reminder.
    if begin.read_text() == state() or (reviewed.exists() and reviewed.stat().st_mtime >= begin.stat().st_mtime):
        begin.unlink()
        return
    marker = {"ended": time.strftime("%Y-%m-%d %H:%M"), "branch": git("branch", "--show-current").strip() or "none",
              "session": name, "transcript": event.get("transcript_path") or event.get("transcriptPath") or ""}
    (notes / f"pending-{name}.json").write_text(json.dumps(marker), encoding="utf-8")


def main():
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        event = {}
    git_dir, top = git("rev-parse", "--absolute-git-dir").strip(), git("rev-parse", "--show-toplevel").strip()
    name = re.sub(r"[^A-Za-z0-9-]", "", str(event.get("session_id") or event.get("sessionId") or ""))[:80]
    if not (git_dir and top and name):
        return
    os.chdir(top)
    notes = Path(git_dir) / "aisdlc-learnings"
    notes.mkdir(exist_ok=True)
    if sys.argv[1] == "start":
        start(notes, name)
    else:
        end(notes, name, event)


main()
