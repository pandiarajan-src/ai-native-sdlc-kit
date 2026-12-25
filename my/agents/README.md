# My agents

One file per agent. The file name is the agent name, for example `my/agents/reviewer.md`.

```markdown
---
name: reviewer
description: Reviews a change for bugs and missing tests.
metadata:
  needs: "ponytail, my/skills/team-review"
---

You are a careful code reviewer ...
```

- **`needs`** is optional. It lists the packs (their `id` in `catalog.yaml`) and own skills that the agent works with. `deploy` offers them when they are missing.
- **The same file goes to Claude and GitHub Copilot unchanged.** Leave out settings that change how only one of them works, such as `model`.
- **An agent cannot start every skill.** Skills with `disable-model-invocation: true` can only be started by a person. List the ones your agent loads in a table under `## Skills`, and the tests check them.
