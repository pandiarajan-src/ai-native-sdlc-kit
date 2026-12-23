---
name: team-review
description: Reviews a code change against the team's own review rules. Use when asked to review code, a diff, a branch or a pull request, or to check a change before opening a pull request.
---

# Team review

Check a change against the team rules below. Report problems only. Do not edit code unless asked.

## Steps

1. **Get the change.** Use the pull request, branch or files you were given. Otherwise review the current branch against the default branch, plus uncommitted and new untracked files. If there is no change, say so and stop.
2. **Find the purpose.** Read the pull request description, linked issue or commit messages. If the purpose is still unclear, say so in the report.
3. **Read around the change.** Open the changed files and the code that calls them. A diff alone hides broken callers.
4. **Check every rule** in the tables below.
5. **Prove each finding.** Name the input or situation that goes wrong. If you cannot, drop it or list it as a question.
6. **Report** in the format below.

## Team rules

<!-- PLACEHOLDERS: general starter rules, not agreed by the team yet.
     Replace them with your own, keep the IDs unique, then delete this comment.
     This repository is public: leave out anything confidential. -->

**Must fix**: blocks the merge.

| ID | Rule |
| --- | --- |
| M1 | The change does what its description says, including empty, missing and very large input. |
| M2 | No passwords, keys, tokens or personal data in code, logs or test data. |
| M3 | Input from outside is validated, and never joined into SQL, shell commands or HTML. |
| M4 | Errors are handled or passed on, never silently ignored. |
| M5 | New behaviour and bug fixes have a test that fails without the change. |
| M6 | Existing APIs, stored data and settings keep working, or the description explains how to migrate. |

**Should fix**: fix now, or agree on a follow-up.

| ID | Rule |
| --- | --- |
| S1 | One purpose per pull request. Unrelated changes go in their own. |
| S2 | Names say what things mean, and new code follows the patterns already used nearby. |
| S3 | No copy of logic that already exists in the repository. |
| S4 | No database or network call inside a loop when one call can do the job. |
| S5 | A new dependency has a stated reason. |
| S6 | Documentation changes together with the behaviour it describes. |

**Do not report**: formatting or anything a linter already checks, personal taste, and problems that were there before this change. The exception is an old problem that breaks M2 or M3: mention it once, marked "existing".

## Report format

Start with the verdict: **Ready to merge**, or **Changes needed** if there is any Must fix. Then list the findings, Must fix first:

```
Changes needed: 1 must fix, 1 should fix

Must fix
- [M4] src/payments/refund.py:42: A timeout from the bank is ignored, so the customer sees "refunded" when no money moved.
  Fix: pass the error on and mark the refund as pending.

Should fix
- [S4] src/orders/list.py:18: One query per order, so 500 orders make 500 queries.
  Fix: load all customers in one query before the loop.

Questions
- Is the old /refund address still used by the mobile app?

Not checked
- The tests were not run.
```

Leave out empty sections. If nothing is wrong, say so in one line and do not invent findings. When you comment on a pull request directly, put each finding on its line with its rule ID.
