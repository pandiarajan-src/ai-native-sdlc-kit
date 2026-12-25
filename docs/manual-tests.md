# Manual tests

Eleven checks, about an hour, in a throwaway repository. Run them before a release or after a big change.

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

## 11. Product agent

```bash
python3 aisdlc.py deploy github-copilot ~/aisdlc-test/shop
```

Untick what is left from earlier tests, tick only `product-agent`, then `A`. Say `y` when it offers Matt Pocock and `delivery-docs`, then `y`.

**Direct.** In that folder run `copilot --agent product-agent` (or pick it in VS Code) and say: "Approvers miss late invoices."

- [ ] It asks numbered questions, each with a recommended answer, instead of writing at once
- [ ] Ask "Which skills did you load?" after the first questions. It names `delivery-docs` and `grilling`
- [ ] After your first answers there is a folder `docs/requirements/REQ-<today>-...` with `status.md` and a draft of `requirements.md`
- [ ] At the end every story has a rank and criteria such as `AC-01.1`. Guesses are under Assumptions
- [ ] It asks for your approval. Before your yes the tracker says `in review`, after it `approved` with your name and the date

**Continue.** Close the session, start a new one with the same agent and say "continue late-invoices, viewers must not see amounts".

- [ ] It finds the folder and does not ask again what you already answered
- [ ] The Product phase goes back to `in review` until you approve again

**Called by another agent.** Start plain `copilot` and say: "Use the product-agent as a subagent to write requirements for exporting invoices as CSV."

- [ ] It returns assumptions and open questions, does not get stuck waiting for an answer, and leaves the phase at `in review`

## Clean up

```bash
rm -rf ~/aisdlc-test my/skills/brainstorming
```
