# My hooks

A hook runs by itself at a certain moment, like a motion sensor. One folder per hook, and the folder name is the hook name.

```
my/hooks/session-brief/hook.json    when it runs, and what
my/hooks/session-brief/brief.py     the script
```

Write `hook.json` in Claude's format, with scripts as `./name.py`. APM translates it for Copilot.

- **Write the end of a session as `sessionEnd`**, not `SessionEnd`. APM turns it into the right name for Claude, but it does not turn `SessionEnd` into Copilot's name.
- **A session that is ending cannot do more work.** Leave a note and act on it at the next start, as `learnings` does.
- **It runs without asking**, on every developer's machine. Read it like you read code.
- **Make it safe to run twice.** Copilot also reads Claude's hooks, so a repository set up for both can run it twice.
- **Use Python, not a shell script**, so it works on Windows. Call it as `python3 ./name.py || python ./name.py`.
- **Be careful with `PreToolUse`.** If such a hook cannot start, for example because Python is missing, the agent's commands are blocked.

## session-brief

Tells the agent where you left off when a session starts: the branch, files not committed yet, and the last five commits. On `main` or `master` it also reminds the agent to make a branch first. It only reads, and it does nothing when Git or Python is missing.

## learnings

Belongs to the skill `document-learnings`. It never writes a lesson itself.

- **Start:** tells the agent to read the lessons in `docs/learnings`, and names earlier sessions that nobody reviewed.
- **End:** leaves a marker when files were changed and the skill did not run. The markers are in `.git/aisdlc-learnings`, stay on your machine and disappear after 30 days.
