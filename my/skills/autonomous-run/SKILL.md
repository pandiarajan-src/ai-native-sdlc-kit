---
name: autonomous-run
description: How one requirement is built without a person, from mandate to final summary. Holds the runner command and the templates for the mandate, the decision log and the summary. Use when somebody wants an unattended, autonomous or overnight run, wants to continue or stop one, or when working as the autonomous-product-owner.
---

# Autonomous run

A run is a relay race. Each session carries the work a stretch, saves it in the requirement's folder and hands over. The **runner** starts the sessions and stops the race. The agent `autonomous-product-owner` runs in each one.

```
docs/requirements/REQ-20261225-csv-export/
  mandate.md      the person's goal and limits. Only the person changes it
  decisions.md    what was decided on the way, and why
  summary.md      the result, for the person
  status.md ...   the rest, see delivery-docs
```

## Start a run

Only a person starts one. Give them this command, filled in, and let them run it in a terminal (on Windows `py`; for Claude the path begins with `.claude`):

```
python3 .github/skills/autonomous-run/scripts/run.py "Approvers can export the invoice list as CSV" --done "The file opens in Excel and 10,000 rows take less than 5 seconds" --check "npm test" --budget 300
```

| Option | Meaning |
| --- | --- |
| `--budget` | The most this run may cost: AI credits for Copilot, US dollars for Claude. Required |
| `--done` | How the person will see that it is finished |
| `--check` | A command that must succeed before the runner believes "finished" |
| `--never` | Something that must not happen. Can be repeated |
| `--hours`, `--sessions` | Limits, 4 hours and 6 sessions unless told otherwise |

To continue after a stop: the same command with the ID instead of the goal. `--help` shows the rest.

## Decide

Write into `decisions.md` ([template](templates/decisions.md)) when a different choice would change what the person gets, what it costs, or how hard it is to change later. Not every small answer is a decision. Never edit an old entry; a new one can replace it.

**How sure** is honest: `low` means a person might well choose differently. Those come first in the summary.

## Finish

Write `summary.md` ([template](templates/summary.md)) for somebody who was asleep. Start it after the first phase with `Result: running` and keep it up to date, because a run can stop at any moment.

| Result | When |
| --- | --- |
| `finished` | Every phase is `approved` or `skipped`, every unit is `done`, every criterion and target is `passed`, everything is committed, and the requirement is `completed` |
| `finished with gaps` | Nothing more can be done without the person. The requirement stays `in progress`, and each gap is in the summary with what was tried |

- **How to check it yourself** is a list of steps that a person can follow in ten minutes: the command, what to click or call, and what they should see. Follow it once yourself before you write "finished".
- **Important decisions** are at most seven, unsure ones first. The rest stays in `decisions.md`.

The runner compares the word `finished` with the files. If they disagree, it starts another session and says what is missing.
