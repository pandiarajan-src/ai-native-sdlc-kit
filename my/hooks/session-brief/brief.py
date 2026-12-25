"""Tell the agent where the work stands when a session starts. Only reads from Git."""
import json
import subprocess


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return result.stdout.rstrip() if result.returncode == 0 else ""


branch = git("branch", "--show-current")
changes = git("status", "--short").splitlines()
commits = git("log", "-5", "--format=%h %s (%an, %ar)")

if branch or commits:
    lines = [f"Git branch: {branch or 'none, a commit is checked out'}"]
    if branch in ("main", "master"):
        lines.append("This is the main branch. Suggest a new branch before changing files.")
    lines += [f"Files not committed yet: {len(changes)}", *changes[:20]]
    if commits:
        lines += ["Last commits:", commits]
    text = "\n".join(lines)
    # Copilot reads the first field, Claude the second.
    print(json.dumps({"additionalContext": text,
                      "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
