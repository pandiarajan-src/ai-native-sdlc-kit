# Pilot checklist (GitHub Copilot)

One real repository, one or two developers, one week. Think of a restaurant's soft opening: real guests, a short menu, and you write down what goes wrong.

Pilot repository: ____________  Developers: ____________  Start: ________  End: ________

## Before day 1 (one person, about 30 minutes)

- [ ] Pick a low-risk repository that people work in every week
- [ ] Note one or two real tasks for the week, such as a small feature and a bug fix
- [ ] Make a branch there, then run this from the hub folder (on Windows use `py`):

  ```bash
  python3 aisdlc.py deploy github-copilot PATH --add superpowers --add openspec
  ```

- [ ] Say `y` when it offers to install OpenSpec
- [ ] Leave [CodeGraph](../README.md#codegraph-a-tool-not-a-skill) out this week. Add it in week two, so you can tell what helped
- [ ] In the pilot repository, run `openspec init --tools none` once. It adds only the `openspec/` folder
- [ ] Commit everything and merge it with a pull request

## Each developer (about 10 minutes)

- [ ] Use an editor that supports skills: VS Code 1.108+, Visual Studio 18.6+ or Copilot CLI. In JetBrains skills are a preview. Eclipse and Xcode do not support them
- [ ] `git pull`, then install OpenSpec: `npm install -g @fission-ai/openspec@2.4.2` (needs Node.js 22.20+)
- [ ] Open Copilot Chat in agent mode and type `/`. You see `brainstorming` and `openspec-propose` in the list. In Copilot CLI, run `/skills list`

## During the week

Start a skill by name. Do not wait for Copilot to pick one by itself.

- [ ] **New feature:** `/brainstorming` for the idea, then `/openspec-propose` for the plan, then `/openspec-apply-change` to build it
- [ ] **Bug:** `/systematic-debugging` and paste the error
- [ ] **Before a pull request:** `/verification-before-completion`
- [ ] **By day 3, one skill of your own:** run the deploy command again with `--add my/skills/team-review`, then try `/team-review` on a real change. To adjust its rules, edit `my/skills/team-review/SKILL.md` in the hub ([how](../my/skills/README.md)) and deploy again

Add a line each time you use a skill:

| Date | Who | Skill | Helped, neutral or got in the way? | Why |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

## End of the week (30 minutes together)

- [ ] Every developer got the skills with `git pull` and needed no help after setup
- [ ] At least two skills helped more often than they got in the way
- [ ] Nobody wants the skills removed
- [ ] You wrote down what was confusing, and which packs to add or drop

**All ticked?** Roll out to the next repository. **Not all?** Fix the top two problems and run one more week.

**To undo everything:** run `deploy github-copilot PATH` again, untick all packs and commit. Delete `openspec/` by hand if you do not want to keep its plans.
