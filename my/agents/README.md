# My agents

One file per agent. The file name is the agent name, for example `my/agents/reviewer.md`.

```markdown
---
name: reviewer
description: Reviews a change for bugs and missing tests.
---

You are a careful code reviewer ...
```

The same file goes to Claude and GitHub Copilot unchanged. Leave out settings that only one of them knows, such as `model`.
