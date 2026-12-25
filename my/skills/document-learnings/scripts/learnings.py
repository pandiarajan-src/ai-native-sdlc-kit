"""Check the lessons in docs/learnings, and note that a session was reviewed. Python 3.8+, no packages.

    learnings.py check             find mistakes in the files, and lessons that are due for a clean-up
    learnings.py done              the same, then stop the reminder about this session
    learnings.py done --earlier    also remove the reminders about earlier sessions
"""
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

LIMIT = 20          # lessons per file
PROMOTE_AT = 3      # times seen
RETIRE_AFTER = 90   # days without use
FILES = ("shared", "product", "design", "architect", "developer", "quality", "archive")
FIELDS = ("When", "Mistake", "Do", "Found by", "Evidence", "Seen", "Last", "State")
VALUES = {"Found by": ("human", "test", "agent"), "State": ("draft", "confirmed")}


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return result.stdout.strip() if result.returncode == 0 else ""


def read(path):
    """The lessons of one file, as (id, fields)."""
    lessons = []
    for part in re.split(r"^## ", path.read_text(encoding="utf-8-sig"), flags=re.M)[1:]:
        title, _, body = part.partition("\n")
        lessons.append((title.strip(), dict(re.findall(r"^- \*\*(.+?):\*\*[ \t]*(.*?)[ \t]*$", body, flags=re.M))))
    return lessons


def check(folder, today):
    """Two lists of sentences: what is wrong, and what is due."""
    wrong, due, seen_ids = [], [], {}
    for path in sorted(folder.glob("*.md")):
        if path.stem not in FILES:
            wrong.append(f"{path.name}: no agent reads this file. Use one of: {', '.join(FILES)}")
        lessons, archived = read(path), path.stem == "archive"
        if len(lessons) > LIMIT and not archived:
            wrong.append(f"{path.name}: {len(lessons)} lessons, the limit is {LIMIT}. Merge, promote or archive some")
        for id, fields in lessons:
            where = f"{path.name}, {id}"
            if not re.fullmatch(r"L-\d{8}(-[a-z0-9]+)+", id):
                wrong.append(f"{where}: the title must look like L-20261225-customer-time-zone")
            if id in seen_ids:
                wrong.append(f"{where}: this ID is also in {seen_ids[id]}")
            seen_ids[id] = path.name
            if missing := [name for name in FIELDS if not fields.get(name)]:
                wrong.append(f"{where}: missing {', '.join(missing)}")
                continue
            for name, allowed in VALUES.items():
                if fields[name] not in allowed:
                    wrong.append(f"{where}: {name} must be one of: {', '.join(allowed)}")
            try:
                seen, last = int(fields["Seen"]), date(*map(int, fields["Last"].split("-")))
            except (ValueError, TypeError):
                wrong.append(f"{where}: Seen must be a number and Last a date like 2026-12-25")
                continue
            if archived:
                continue
            if seen >= PROMOTE_AT:
                due.append(f"{where}: seen {seen} times. Promote it to a test or a rule")
            elif (today - last).days > RETIRE_AFTER:
                due.append(f"{where}: not used since {last}. Move it to archive.md")
    return wrong, due


def main(args):
    if args not in (["check"], ["done"], ["done", "--earlier"]):
        print(__doc__)
        return 2
    folder = Path(git("rev-parse", "--show-toplevel") or ".") / "docs/learnings"
    wrong, due = check(folder, date.today())
    for title, lines in (("Correct these", wrong), ("Due for a clean-up", due)):
        if lines:
            print(f"{title}:", *lines, sep="\n- ")
    if wrong:
        return 1
    if not due:
        print("The lessons are in order.")
    if args[0] == "done" and (git_dir := git("rev-parse", "--absolute-git-dir")):
        # The hook my/hooks/learnings reads this folder. It is inside .git, so it is never committed.
        notes = Path(git_dir) / "aisdlc-learnings"
        notes.mkdir(exist_ok=True)
        (notes / "reviewed").write_text("")
        if "--earlier" in args:
            for marker in notes.glob("pending-*.json"):
                marker.unlink()
        print("Noted: this session was reviewed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
