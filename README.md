# ai-native-sdlc-kit

Pick AI skills, agents, MCP servers and hooks from one menu and put them into any repository, for Claude or GitHub Copilot.

Think of a shop counter: this hub holds the menu and your own recipes. [Microsoft APM](https://github.com/microsoft/apm) is the delivery company that fetches everything else.

## Use it

You need Git and either [uv](https://docs.astral.sh/uv/) or Python 3.11+.

```bash
python3 aisdlc.py deploy claude ~/code/payments-api            # macOS, Linux
python3 aisdlc.py deploy github-copilot ~/code/payments-api
```

```powershell
py aisdlc.py deploy claude C:\code\payments-api                 # Windows
```

Tick what you want, press `A` or Enter to accept, then commit the changes in that repository. Your teammates get the skills with `git pull`.

Some packs need a program on each developer's machine, such as `openspec`. `deploy` offers to install what is missing. A teammate who only cloned the repository runs:

```bash
python3 aisdlc.py doctor ~/code/payments-api
```

Run `deploy` again at any time to add or remove packs. What you have now is already ticked. Claude and Copilot each keep their own choice, so changing one leaves the other alone.

To undo a deploy, run it again and untick everything, or delete the changes with Git.

## What it does for you

- **Not a git repository?** It warns you and carries on.
- **Agent without its toolbox?** It names the packs the agent needs and offers to add them.
- **Same skill name twice?** It stops, asks which one to keep and remembers your answer.
- **File already in the repository?** It is never overwritten.
- **Skills left from an earlier run?** It shows them and asks whether to delete them. This happens when a `.gitignore` rule hides `.claude/`, because cleaning with Git skips ignored files.
- **Harness folder ignored by Git?** It warns you that your team will not get the skills.
- **Program missing or too old?** It shows the exact command and asks before installing. Node.js, Python and uv you install yourself.
- **Vendor hooks and servers?** The ones hidden inside a pack are not installed. They can run code by themselves, so approve them on purpose with `apm approve`. CodeGraph and the ones in `my/` are different: you tick them yourself.

## CodeGraph: a tool, not a skill

The other packs are recipe books. CodeGraph is a kitchen appliance: it has to be plugged in. It keeps a map of your code on your own machine, so the agent asks one question instead of opening many files.

| Step | How often | How |
| --- | --- | --- |
| Connect the agent | Once per repository | Tick CodeGraph in `deploy`, then commit `.mcp.json` |
| Install the program and build the map | Once per developer and clone | `python3 aisdlc.py doctor PATH`, and say yes |
| Trust it | Once per clone | Restart the agent and say yes when it asks about the folder or the server |

The map is in `.codegraph/`. Git ignores it, and it updates itself while the agent runs.

- **Claude and Copilot share `.mcp.json`.** Connect it for one, and the other sees it too.
- **VS Code** reads that file in its Copilot mode, not in the older Local mode.
- **JetBrains** does not read it. Each developer runs `codegraph install --target=copilot-jetbrains` once.
- **Graphify and Understand-Anything** also map code. Pick one of the three per repository.
- **Usage statistics** are off when the agent or `doctor` starts it. To turn them off for commands you type yourself, run `codegraph telemetry off`.

## Your own agents: one requirement, one folder

A role agent is a job description. The skills are its toolbox, so `deploy` offers the packs that the agent needs.

| Agent | What it does | Writes |
| --- | --- | --- |
| `product-agent` | Interviews you and turns a need into ranked stories with acceptance criteria | `requirements.md` |
| `design-agent` | Paths, wireframes and mockups. Without a UI: the experience of API callers | `design.md`, `mockups/` |
| `architect-agent` | Compares options, models the domain and cuts the work into units | `architecture.md`, `units.md`, `docs/adr/` |
| `developer-agent` | Builds one unit at a time with tests, fixes problems, scans old code | Code and unit tests |
| `quality-agent` | Proves each criterion and target with integration, contract, security and load tests | `test-report.md` and tests |
| `autonomous-product-owner` | Runs the five others alone until one requirement is finished | `summary.md`, `decisions.md` |

It works like a patient file. Each requirement gets one ID and one folder, and every agent reads the tracker first and updates it last:

```
docs/requirements/REQ-20261225-late-invoices/
  status.md          the tracker: state and approval of each phase, and what comes next
  requirements.md    what to build and why
  design.md ...      one file per phase
```

| Tool | Start it |
| --- | --- |
| Copilot CLI | `copilot --agent product-agent`, or `/agent` in a session |
| VS Code | Pick `product-agent` in the agent list of the chat |
| Claude Code | `claude --agent product-agent` |

**Approval:** when you work with an agent yourself, it warns you if an earlier phase is not approved and asks whether to go on. When agents call each other, they go on without waiting, and you approve the phases at the end.

Then say what you need, or `continue REQ-20261225-late-invoices` on another day. Commit the folder so that your team can continue too.

**All in one go:** in a normal chat say "Use delivery-docs to run the whole chain for: approvers miss late invoices". It calls the five agents one after another. **Approve at the end** with "approve REQ-20261225-late-invoices".

### They learn from mistakes

It works like a shift handover book. Every agent reads the lessons before its work and adds new ones after it, with the skill `document-learnings`.

```
docs/learnings/
  shared.md        for every agent
  developer.md     for one role, also product, design, architect and quality
  archive.md       old lessons, not read
```

| Moment | What happens |
| --- | --- |
| You correct a decision | The agent writes the lesson down as `confirmed` |
| The agent finds its own mistake | It writes a `draft`. You say "keep, change or drop" |
| A session ends without this | The hook `learnings` leaves a marker, and the next session offers a review |
| A file has 20 lessons, or one is not used for 90 days | Lessons are merged or archived |
| The same mistake is seen 3 times | The agent proposes a test or a rule instead of the note |

Commit `docs/learnings`, so that the whole team's agents learn. In a normal chat say "Use document-learnings to record what we learned".

### Let them work alone: `autonomous-product-owner`

It is the site manager, and the five agents are the trades. You give the goal and the budget, and it builds **one requirement** from start to end without asking you. Then it stops.

**1. Install it.** `deploy` offers the five agents and the packs they need. Commit the result.

```bash
python3 aisdlc.py deploy github-copilot ~/code/shop     # tick autonomous-product-owner
```

**2. Start it** in that repository, in a terminal. Open `copilot` there once before, sign in and trust the folder.

```bash
python3 .github/skills/autonomous-run/scripts/run.py "Approvers can export the invoice list as CSV" \
  --done "The file opens in Excel and 10,000 rows take less than 5 seconds" \
  --check "npm test" --budget 300
```

On Windows type `py` and write it on one line. For Claude Code the path begins with `.claude`, and the budget is in US dollars.

| Option | Meaning |
| --- | --- |
| `--budget` | The most it may cost, in Copilot AI credits. Required. Start small |
| `--done` | How you will see that it is finished. The clearer, the better the result |
| `--check` | A command that must succeed before the runner believes "finished" |
| `--never "..."` | Something that must not happen. Can be repeated |
| `--hours 4`, `--sessions 6` | Limits. The sessions share the budget equally |
| `--web`, `--sandbox` | Copilot: allow reading web pages, run commands in its sandbox |

**3. What happens.** The runner makes a branch `autonomous/REQ-...` and starts one session after another. Each one reads the tracker and goes on. The agent answers the questions of the five agents, checks each result, sends it back up to three times, approves in your name and commits.

| It stops when | Then |
| --- | --- |
| The requirement is finished, and files, tests and your `--check` agree | Read the summary |
| Only you can solve what is left | The summary lists the gaps and what was tried |
| Time or budget is used up, or three sessions brought no progress | Start the same command with `REQ-...` instead of the goal to continue |

Press Ctrl+C to stop it yourself. Nothing that was saved is lost.

**4. Read the result**, in `docs/requirements/REQ-.../`:

| File | Tells you |
| --- | --- |
| `summary.md` | What was built, how to check it yourself, the important decisions, the proof, and what is left for you |
| `decisions.md` | Every decision with its reason, how sure the agent was, and how to change it |
| `test-report.md` | The result of each acceptance criterion |

Then review the branch like any other: `git diff main...autonomous/REQ-...`. You merge, never the agent.

**Safety:** it decides, changes files and runs commands without asking. Pushing, merging and deploying are forbidden, but such a rule is no wall. Use a container or `--sandbox`, never a machine with access to production. The budget is a soft limit, because usage is only known after each answer. Keep the computer awake (`caffeinate -i` before the command on a Mac).

Architect, Developer and Quality use CodeGraph when it is connected. They also work without it.

## Your own MCP servers and hooks

| | What it is | Lands in | Ready to use |
| --- | --- | --- | --- |
| [MCP server](my/mcp/README.md) | A wall socket: connects the agent to another system | `.mcp.json`, shared by Claude and Copilot | `azure-devops`: boards, wiki, pipelines, repos |
| [Hook](my/hooks/README.md) | A motion sensor: runs by itself at a certain moment | `.claude/settings.json` or `.github/hooks/` | `session-brief`: tells the agent the branch, open changes and last commits. `learnings`: reminds it of lessons |

`deploy` asks for the settings of a server, such as your Azure DevOps organization, and remembers the answers. You never edit `.mcp.json` by hand.

A hook runs on every developer's machine without asking. Agents only run it after the developer trusts the folder.

## Without the menu

```bash
python3 aisdlc.py deploy claude PATH --add superpowers --add my/skills/api-review
python3 aisdlc.py deploy claude PATH --add codegraph
python3 aisdlc.py deploy github-copilot PATH --add my/mcp/azure-devops --set organization=contoso
python3 aisdlc.py deploy claude PATH --remove ponytail
python3 aisdlc.py deploy claude PATH --add superpowers --keep brainstorming=superpowers
python3 aisdlc.py deploy claude PATH --add openspec --dry-run
```

## What is in the hub

| Path | What it is |
| --- | --- |
| `catalog.yaml` | The vendor packs, each fixed to an exact commit |
| `catalog.contents.json` | The skills and agents in each pack, used to spot clashes. Generated |
| `my/skills`, `my/agents`, `my/mcp`, `my/hooks` | Your own skills, agents, MCP servers and hooks |
| `aisdlc.py`, `aisdlc/` | The launcher and the tool |

## Update the vendor packs

```bash
python3 aisdlc.py sync
```

It lists newer versions, tries them in a temporary folder and updates the catalog after you say yes. Then commit the change, and run `deploy` again on each repository that should get it.

On GitHub this runs every Monday and opens a pull request. For that, turn on "Allow GitHub Actions to create and approve pull requests" under Settings > Actions > General.

- **Previews** such as `v2.0.0-beta.1` are never offered.
- **A tag that moved** to another commit is refused, because the vendor changed something you already approved.
- **A new version of a skill pack that installs no skills** stays out. The other packs still update.

## Machines with no network

Like packing a lunch box at home: everything goes in where there is a network, and nothing is fetched where there is none.

**1. Where there is a network**, make one zip for the system of the other machine. This also needs Node.js:

```bash
python3 aisdlc.py bundle --for windows        # or linux, macos
```

**2. Copy the zip** to the other machine (about 390 MB) and unzip it. On Windows use a short folder such as `C:\aisdlc`.

**3. Run it from there** as usual. The menu, the checks and the program installs all work:

```powershell
py aisdlc.py deploy claude C:\code\payments-api
py aisdlc.py doctor C:\code\payments-api
```

That machine must already have Git 2.45+ and Python 3.11.9 to 3.14. OpenSpec and Understand-Anything also need Node.js 22.20+, and CodeGraph needs any Node.js that has npm. The bundles are for 64-bit Intel/AMD on Windows and Linux, and for Apple silicon on a Mac.

- **A damaged or changed bundle** is refused. Compare the SHA-256 that `bundle` prints to check the zip after copying.
- **Your own skills** in `my/` come along, and you can still edit them there.
- **Skills that use the internet themselves**, for example to search the web, still cannot do that part.
- **Updates** need a network: run `sync`, then make a new bundle.

## What lands in your repository

| Path | What it is |
| --- | --- |
| `.claude/` or `.github/` | The skills and agents, in `skills/` and `agents/` |
| `.mcp.json` | How the agent reaches CodeGraph and your MCP servers, only if you picked one. Other entries stay |
| `.claude/settings.json`, `.claude/apm-hooks.json`, `.github/hooks/` | Your hooks, only if you picked one. Other settings stay |
| `apm.yml`, `apm.lock.yaml` | What was chosen, and the exact versions |
| `.gitattributes` | Marks the installed files as generated, so GitHub folds them in reviews |
| `.aisdlc/` | Copies of your own items, and your answers about clashes and MCP servers |

Commit all of these. There is nothing to clean up: the download cache `apm_modules/` is deleted after each install (unless the repository also uses APM for its own packages). `.apm-local/` is a tiny APM note about this machine that Git ignores.

## Try it with your team

The [pilot checklist](docs/pilot-checklist.md) is one page: one repository, one or two developers, one week.

## Develop

```bash
uv run pytest               # quick tests
uv run pytest -m network    # installs all vendor packs for both harnesses
```

The steps to test by hand are in [docs/manual-tests.md](docs/manual-tests.md).
