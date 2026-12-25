# Manual tests

Eleven checks, about two hours, in a throwaway repository. Run them before a release or after a big change.

Run every command from the hub folder unless it says otherwise. On Windows use Git Bash, and `py` instead of `python3`.

The skill counts are for the versions in the catalog on 23 December 2026. They can change after a vendor update.

## Setup

```bash
git switch main && git pull
git init ~/aisdlc-test/shop
git -C ~/aisdlc-test/shop commit --allow-empty -m start
```

## 1. Deploy for Claude

```bash
python3 aisdlc.py deploy claude ~/aisdlc-test/shop
```

Type `2 9`, then `A`, then `y`. If it offers to install OpenSpec, say `n` for now.

- [ ] `.claude/skills` has 40 skills
- [ ] There is no `apm_modules` folder

## 2. Deploy for Copilot

```bash
python3 aisdlc.py deploy github-copilot ~/aisdlc-test/shop
```

Type `1`, then `A`, then `y`.

- [ ] `.github/skills` has 15 skills
- [ ] It says the Claude packs are "Not touched"

## 3. Your own skill, with a name clash

```bash
mkdir -p my/skills/brainstorming
printf -- '---\nname: brainstorming\ndescription: Use when the user wants ideas.\n---\n\nReply with exactly three ideas.\n' > my/skills/brainstorming/SKILL.md
python3 aisdlc.py deploy claude ~/aisdlc-test/shop
```

Type `1` and the number of `brainstorming` (such as `1 12`), then `A`. At the warning choose `2` (yours), then `y`. Say `n` to OpenSpec if asked.

- [ ] The plan says "Superpowers, without brainstorming"
- [ ] `.claude/skills/brainstorming/SKILL.md` is your version

## 4. The agents use the skills

The automatic tests cannot check this one.

- [ ] **Claude:** open Claude Code in `~/aisdlc-test/shop` and type `/brainstorming names for a tea shop`. It gives exactly three ideas
- [ ] **Copilot:** open the folder in VS Code and ask Copilot in agent mode "Which skills do you have?" It lists Superpowers skills. It may list the Claude ones too, because Copilot also reads `.claude/skills`

## 5. Remove packs

```bash
python3 aisdlc.py deploy claude ~/aisdlc-test/shop
```

Type `1 2` and the number of `brainstorming`, then `A`, then `y`. Say `n` to OpenSpec if asked.

- [ ] `.claude/skills` has only the 13 OpenSpec skills
- [ ] `.github/skills` still has 15

## 6. A teammate's machine

```bash
git -C ~/aisdlc-test/shop add -A
git -C ~/aisdlc-test/shop commit -m skills
git clone ~/aisdlc-test/shop ~/aisdlc-test/teammate
python3 aisdlc.py doctor ~/aisdlc-test/teammate
```

Say `y` if it offers to install OpenSpec on this machine, then run `doctor` again.

- [ ] It says "Everything is ready."

## 7. A vendor update

The branch `test-sync` has an older Superpowers on purpose. `main` is not touched.

**On your machine**

```bash
git switch test-sync
python3 aisdlc.py sync
```

Say `y`.

- [ ] Superpowers goes from v7.0.2 to v7.1.0 or newer

Undo it:

```bash
git restore .
git switch main
```

**On GitHub**

Open Actions > Vendor updates > Run workflow, choose the branch `test-sync` and run it.

- [ ] A pull request into `test-sync` shows the old and new version, and which scripts changed

Close the pull request without merging it, so that this test works again next time.

## 8. No network

Making the bundle needs Node.js. Use `--for windows` or `--for linux` if that is your system.

```bash
python3 aisdlc.py bundle --for macos --output ~/aisdlc-test
cd ~/aisdlc-test
python3 -m zipfile -e aisdlc-macos-*.zip .
git init offline-shop
```

Now turn off Wi-Fi and unplug the cable. Then:

```bash
python3 aisdlc-offline/aisdlc.py deploy claude offline-shop
```

Type `1 9`, then `A`, then `y`. Say `y` if it offers to install OpenSpec.

- [ ] `offline-shop/.claude/skills` has 28 skills
- [ ] `python3 aisdlc-offline/aisdlc.py doctor offline-shop` says "Everything is ready."
- [ ] `python3 aisdlc-offline/aisdlc.py sync` says that this is a bundle for machines with no network

Turn the network on again and go back to the hub folder.

## 9. CodeGraph

```bash
python3 aisdlc.py deploy github-copilot ~/aisdlc-test/shop
```

Type `10`, then `A`, then `y`. Say `y` when it offers to install `codegraph` and to make the code map.

- [ ] `.mcp.json` has an entry `codegraph`
- [ ] `git -C ~/aisdlc-test/shop status --short` does not list `.codegraph`
- [ ] **Copilot:** open the folder in VS Code or Copilot CLI, trust it, and ask "Use codegraph to explain this repository". It calls `codegraph_explore`
- [ ] **Claude:** open Claude Code there and approve `codegraph`. `/mcp` shows it as connected
- [ ] Run the deploy command again and untick `10`. The entry is gone from `.mcp.json`

A real repository shows more than this almost empty one, so try it there too.

## 10. Your own MCP server and hook

```bash
python3 aisdlc.py deploy github-copilot ~/aisdlc-test/shop
```

Type the numbers of `azure-devops` and `session-brief`, then `A`. Give your organization's name, press Enter for all toolsets, then `y`.

- [ ] `.mcp.json` has `https://mcp.dev.azure.com/` with your organization
- [ ] Open the folder in VS Code (Copilot mode) or Copilot CLI, trust it, and sign in when asked
- [ ] Ask "List my Azure DevOps projects". It lists them
- [ ] In a new session ask "Which branch am I on, and what is not committed? Do not run a command." It knows
- [ ] Run deploy again. It does not ask for the organization a second time

Untick both to remove them.

## 11. The five role agents

```bash
python3 aisdlc.py deploy github-copilot ~/aisdlc-test/shop
```

Untick what is left from earlier tests, tick the five agents, then `A`. Say `y` when it offers what they need, then `y`. A small real project is better than the empty test repository, because then Design and Developer have something to look at.

**Product, with you.** Run `copilot --agent product-agent` (or pick it in VS Code) and say: "Approvers miss late invoices."

- [ ] It asks numbered questions with recommended answers before it finishes anything
- [ ] After your first answers there is a folder `docs/requirements/REQ-<today>-...` with `status.md` and a draft of `requirements.md`
- [ ] Ask "Which skills did you load?" It names `delivery-docs` and `grilling`
- [ ] Before your approval the tracker says `in review`, after it `approved` with your name and the date

**Continue in a new session.** `copilot --agent design-agent`, then "continue late-invoices".

- [ ] It finds the folder and does not ask again what you already answered
- [ ] `mockups/` has a page that opens with a double click and shows the empty and the error state

**The rest.** A new session for each: `architect-agent`, `developer-agent`, `quality-agent`, with "continue late-invoices".

- [ ] Architect: at least two options, and `units.md` names every criterion
- [ ] Developer: tests carry the criterion, such as `AC-01.1`. It shows the test command and its result
- [ ] Quality: every criterion is passed, failed or not tested. It changed no product code
- [ ] Start one agent while the phase before it is only `in review`: it warns you and asks

**The whole chain.** Start plain `copilot` and say: "Use delivery-docs to run the whole chain for: export the invoice list as CSV."

- [ ] It calls the agents one after another and does not wait for you in between
- [ ] At the end every phase is `in review` or `skipped`, and it lists assumptions and open questions
- [ ] Say "approve all phases". The requirement becomes `completed`, or it says what is missing

## 12. The agents learn

In the repository of test 11, with the hook `learnings` ticked. Trust the folder first.

- [ ] Start the developer-agent on a small change and correct one of its decisions, with a reason. `docs/learnings/developer.md` or `shared.md` gets a lesson with your reason, `Found by: human` and `State: confirmed`
- [ ] Ask for a similar change in a new session. It names the lesson and does not repeat the mistake
- [ ] In a new session let plain `copilot` change a file, then type `/exit` at once. The next session says that one session was not reviewed, and offers it
- [ ] Say "skip the review". The session after that does not mention it again
- [ ] A session with a simple question and no change leaves no reminder

## 13. The autonomous product owner

Do test 11 first. Use a small project in a container or on a machine without access to production. Tick `autonomous-product-owner` in deploy, say `y` to what it needs, and commit.

```bash
python3 .github/skills/autonomous-run/scripts/run.py "A health page shows the version of the app" --check "npm test" --budget 100 --sessions 2 --hours 1
```

- [ ] It shows branch and limits, and starts only after `y`
- [ ] In the log, the five agents were **called as agents**. If `decisions.md` says that the manager did a phase itself, tell us
- [ ] It never waits for you, and each phase becomes `approved` with `by autonomous-product-owner for <your name>`
- [ ] It ends by itself. There is one new folder in `docs/requirements`, and `summary.md` says `finished` or `finished with gaps`
- [ ] Follow "How to check it yourself". It works as described
- [ ] Nothing was pushed (`git log origin/main..` shows only local commits)
- [ ] Start a second one, press Ctrl+C after a few minutes, then continue it with its ID. It goes on where it stopped

## Clean up

```bash
rm -rf ~/aisdlc-test my/skills/brainstorming
```
