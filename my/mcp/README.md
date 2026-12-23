# My MCP servers

One file per server. The file name is the server name, for example `my/mcp/azure-devops.yaml`.

```yaml
server:
  url: https://example.com/{team}        # or command: and args: for a program on the developer's machine
ask:
  team:
    question: "Team name"
    default: core                        # leave this out when an answer is required
note: Shown after deploy.
```

It appears in the `deploy` menu the next time you run it, and lands in `.mcp.json` in the repository.

- **`ask` is for settings, never for passwords.** The answers are committed. For a secret write `${MY_TOKEN}` in `headers`, and let each developer set that variable.
- **Change an answer later:** `deploy claude PATH --yes --set team=billing`

## Azure DevOps

Pick `azure-devops` in `deploy`, answer two questions, and commit. The toolsets for boards are `wit` (work items) and `work` (boards and sprints). `all` includes everything.

| Where | What each developer does |
| --- | --- |
| VS Code (Copilot mode), Copilot CLI | Sign in with a Microsoft work account when asked |
| Claude Code | Needs an [app registration](https://learn.microsoft.com/azure/devops/mcp-server/remote-mcp-server) by your Entra administrator first. Then add `oauth: {clientId: YOUR-ID, callbackPort: 3118}` under `server` in `azure-devops.yaml` |

The organization must be connected to Microsoft Entra ID. Personal Microsoft accounts do not work.
