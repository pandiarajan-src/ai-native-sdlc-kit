"""Command line for the hub: aisdlc deploy, aisdlc doctor, aisdlc sync, aisdlc bundle, aisdlc catalog."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

from ruamel.yaml import YAML

from . import bundle as bundles
from . import clashes, offline, programs
from . import sync as vendors
from .hub import HUB, HubError, Item, load_mine, load_packs
from .target import HARNESSES, Target, is_git_repo


def count(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def show_menu(items: list[Item], ticked: set[str]) -> None:
    def line(number: int, item: Item, details: str) -> None:
        print(f"  {number:>2} [{'x' if item.id in ticked else ' '}] {item.name:<24} {details}")

    print("\nVendor packs (whole repo)")
    for number, item in enumerate(items, 1):
        if not item.mine:
            size = "1 tool" if item.server else count(len(item.skills), "skill")
            size += f", {count(len(item.agents), 'agent')}" if item.agents else ""
            needs = f"   needs: {', '.join(n['program'] for n in item.needs)}" if item.needs else ""
            line(number, item, f"{str(item.version):<12} {size}{needs}")
    print("\nMy skills, agents, MCP servers and hooks (pick any)")
    for number, item in enumerate(items, 1):
        if item.mine:
            line(number, item, item.kind + ("   runs by itself on every developer's machine" if item.hook else ""))
    if not any(item.mine for item in items):
        print("  None yet. Add them under my/ in the hub.")


def parse_numbers(text: str, highest: int) -> set[int]:
    numbers: set[int] = set()
    for part in text.replace(",", " ").split():
        first, _, last = part.partition("-")
        chosen = range(int(first), int(last or first) + 1)
        if not chosen or chosen[0] < 1 or chosen[-1] > highest:
            raise ValueError(part)
        numbers.update(chosen)
    return numbers


def pick(items: list[Item], ticked: set[str]) -> set[str]:
    ticked = set(ticked)
    while True:
        show_menu(items, ticked)
        answer = input("\nType numbers to tick or untick (like 1 3 5-7), q to quit or (A to accept or Enter) to continue: ").strip().lower()
        if answer in ("q", "quit"):
            raise KeyboardInterrupt
        if answer in ("", "a", "accept"):
            return ticked
        try:
            ticked ^= {items[number - 1].id for number in parse_numbers(answer, len(items))}
        except ValueError:
            print(f"Please type numbers from 1 to {len(items)}, A or q.")


def select_by_id(items: list[Item], ticked: set[str], add: list[str], remove: list[str]) -> set[str]:
    known = {item.id for item in items}
    for wanted in [*add, *remove]:
        if wanted not in known:
            raise HubError(f"'{wanted}' is not in the hub. Choose from: {', '.join(sorted(known))}")
    return (ticked | set(add)) - set(remove)


def add_needed(items: list[Item], ticked: set[str], interactive: bool) -> set[str]:
    """Offer the packs and own skills that a ticked agent works with. Without the menu, only warn."""
    names = {item.id: item.name for item in items}
    needed = {id: None for item in items if item.id in ticked for id in item.uses}  # a dict keeps the order
    uses = {item.id: item.uses for item in items}
    todo = list(needed)
    while todo:  # an agent can need other agents, which need packs of their own
        new = [id for id in uses.get(todo.pop(), []) if id not in needed]
        needed.update(dict.fromkeys(new))
        todo += new
    if unknown := needed.keys() - names.keys():
        raise HubError(f"An agent needs something that is not in the hub: {', '.join(sorted(unknown))}. Check its `needs` line in my/agents.")
    missing = [id for id in needed if id not in ticked]
    if not missing:
        return ticked
    agents = ", ".join(item.name for item in items if item.id in ticked and set(item.uses) & set(missing))
    print(f"\n{agents} will not work well without: {', '.join(names[id] for id in missing)}.")
    if interactive:
        return ticked | set(missing) if yes_or_no("Add what is missing? [Y/n] ") else ticked
    print(f"Warning: not selected. To add: {' '.join(f'--add {id}' for id in missing)}")
    return ticked


def make_decider(items: list[Item], keep: dict[str, str], remembered: dict[str, str], interactive: bool):
    names = {item.id: item.name if not item.mine else "My skills and agents" for item in items}
    names[clashes.REPO] = "the one already in this repo"
    by_id = {item.id: item for item in items}

    def decide(kind: str, name: str, owners: list[str]) -> str:
        print(f"\nWarning: the {kind} \"{name}\" is in: {', '.join(names[o] for o in owners)}.")
        # Files already in the repo are never overwritten, so they are the only thing to keep.
        options = [clashes.REPO] if clashes.REPO in owners else owners
        for source, note in ((keep.get(name), "as you asked"), (remembered.get(f"{kind}:{name}"), "your earlier choice")):
            if source in options:
                print(f"Keeping {names[source]} ({note}).")
                return source
        if not interactive:
            raise HubError(f"Nothing was installed. Say which one to keep, for example: --keep {name}={options[0]}")
        for number, owner in enumerate(options, 1):
            lost = [by_id[o].name for o in owners if o not in (owner, clashes.REPO) and kind == "agent" and not by_id[o].mine]
            print(f"  {number}  Keep {names[owner]}" + (f" (leaves out all of {', '.join(lost)})" if lost else ""))
        print("  q  Cancel, install nothing")
        while True:
            answer = input("Which one? ").strip().lower()
            if answer == "q":
                raise KeyboardInterrupt
            if answer.isdigit() and 1 <= int(answer) <= len(options):
                return options[int(answer) - 1]

    return decide


def answer_questions(target: Target, chosen: list[Item], given: dict[str, str], interactive: bool) -> None:
    """Fill target.answers for the chosen MCP servers: from --set, an earlier run, or by asking."""
    if unknown := given.keys() - {name for item in chosen for name in item.ask}:
        raise HubError(f"Nothing that you picked asks for: {', '.join(sorted(unknown))}")
    for item in (i for i in chosen if i.ask):
        answers = target.answers.setdefault(item.server_name, {})
        for name, ask in item.ask.items():
            default, answer = ask.get("default", ""), given.get(name) or answers.get(name)
            while not answer and interactive:
                answer = input(f"\n{ask['question']}{f' [{default}]' if default else ''}: ").strip() or default
            answer = (answer or default).replace(" ", "")
            if not answer:
                raise HubError(f"Nothing was installed. {item.name} needs an answer, for example: --set {name}=VALUE")
            if not re.fullmatch(r"[\w.,-]+", answer):
                raise HubError(f"Nothing was installed. '{answer}' cannot be used for {name}: use only letters, numbers and . , _ -")
            answers[name] = answer


def ask_about_leftovers(target: Target, items: list[Item], interactive: bool) -> list[Path]:
    """Return the leftovers the user wants deleted."""
    found = target.leftovers(items)
    if not found:
        return []
    folders = sorted({p.parent.relative_to(target.path).as_posix() for p in found})
    names = ", ".join(p.name for p in found[:5]) + (", ..." if len(found) > 5 else "")
    print(f"\nWarning: {len(found)} of the hub's skills or agents are already in {', '.join(folders)},"
          f" but not recorded in apm.lock.yaml:\n  {names}")
    print("They are probably left from an earlier run. Git does not track them, so cleaning with Git can miss them.")
    if not interactive:
        print("Left as they are. Run without --add, --remove and --yes to be asked about deleting them.")
        return []
    if input("Delete them? Edits you made to them would be lost. [y/N] ").strip().lower() in ("y", "yes"):
        return found
    return []


def yes_or_no(question: str) -> bool:
    return input(question).strip().lower() in ("", "y", "yes")


def deploy(args: argparse.Namespace) -> None:
    path = Path(args.path).expanduser().resolve()
    if not path.is_dir():
        raise HubError(f"There is no folder at {path}.")
    if path == HUB or HUB in path.parents:
        raise HubError("That folder is the hub itself. Give the path of the repository to deploy into.")
    if not is_git_repo(path):
        print(f"Warning: {path} is not a git repository. Continuing anyway.")

    interactive = sys.stdin.isatty() and not (args.add or args.remove or args.yes)
    keep = dict(pair.partition("=")[::2] for pair in args.keep)
    items = load_packs() + load_mine()
    target = Target(path)
    before = target.installed(items, args.harness)
    if interactive:
        ticked = pick(items, before)
    else:
        ticked = select_by_id(items, before, args.add, args.remove)
    ticked = add_needed(items, ticked, interactive)

    delete = ask_about_leftovers(target, items, interactive and not args.dry_run)
    wanted = [item for item in items if item.id in ticked]
    existing = target.existing_names(args.harness, items, delete)
    chosen, left_out, choices = clashes.resolve(
        wanted, existing, make_decider(items, keep, target.load_choices().get(args.harness, {}), interactive))
    answer_questions(target, chosen, dict(pair.partition("=")[::2] for pair in args.set), interactive)
    items, chosen = ([item.filled(target.answers.get(item.server_name, {})) for item in group] for group in (items, chosen))
    if foreign := target.foreign_servers(chosen):
        raise HubError(f"Nothing was installed. .mcp.json already has its own entry for {', '.join(foreign)}."
                       " Delete that entry to let the hub manage it, or leave the pack out.")
    if not chosen and not before and not delete:
        print("Nothing selected, so nothing to do.")
        return

    after = {item.id for item in chosen}
    print(f"\nPlan for {path} ({args.harness})")
    for item in items:
        if item.id in after:
            skipped = f", without {', '.join(sorted(left_out[item.id]))}" if item.id in left_out else ""
            print(f"  {'keep   ' if item.id in before else 'install'} {item.name}{skipped}")
        elif item.id in before:
            print(f"  remove  {item.name}")
        elif item.id in ticked:
            print(f"  skip    {item.name} (name clash)")
    if delete:
        print(f"  delete  {len(delete)} left from an earlier run")
    for other in HARNESSES:
        names = [item.name for item in items if item.id in target.installed([item], other)]
        if other != args.harness and names:
            print(f"Not touched, installed for {other}: {', '.join(names)}")
    if hidden := target.ignored_by_git(args.harness, any(item.server for item in chosen)):
        print(f"Warning: a Git ignore rule hides {' and '.join(hidden)}. Your team will not get what is installed there.")
    if args.dry_run:
        print("Dry run: nothing was changed.")
        return
    if interactive and not yes_or_no("\nGo ahead? [Y/n] "):
        raise KeyboardInterrupt

    print("\nInstalling with Microsoft APM. The first download can take a couple of minutes ...", flush=True)
    target.deploy(args.harness, items, chosen, left_out, choices, args.verbose, delete)
    skills = sum(len(item.skills) - len(left_out.get(item.id, ())) for item in chosen)
    names = ", ".join(item.name for item in chosen if item.server)
    hooks = ", ".join(item.name for item in chosen if item.hook)
    print(f"Done: {count(skills, 'skill')} and {count(sum(len(i.agents) for i in chosen), 'agent')} in place."
          f"{f' {names} connected in .mcp.json.' if names else ''}{f' Hooks: {hooks}.' if hooks else ''}"
          " Review the changes and commit them so your team gets them.")
    for item in chosen:
        if item.note:
            print(f"\n{item.name}: {item.note}")
    ask = yes_or_no if interactive else None
    if any(item.needs for item in chosen):
        print("\nPrograms these packs need on this machine:")
        programs.check(chosen, ask)
    programs.set_up(chosen, path, ask)


def doctor(args: argparse.Namespace) -> None:
    path = Path(args.path).expanduser().resolve()
    target = Target(path)
    if not target.manifest.exists():
        raise HubError(f"There is no apm.yml in {path}, so nothing was deployed there.")
    items = load_packs()
    installed = [item for item in items if any(item.id in target.installed([item], harness) for harness in HARNESSES)]
    if not any(item.needs for item in installed):
        print("The packs in this repository need no programs.")
        return
    print("Programs the packs in this repository need on this machine:")
    ask = yes_or_no if sys.stdin.isatty() else None
    ready = programs.check(installed, ask, args.yes)
    if not programs.set_up(installed, path, ask, args.yes) or not ready:
        raise SystemExit(1)
    print("\nEverything is ready.")


def read_contents(packs: list[Item], verbose: bool) -> dict:
    """Install every pack into a temporary folder and list what arrives."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Target(Path(tmp))
        target.deploy("claude", packs, packs, {}, {}, verbose)
        lock = YAML(typ="safe").load((target.path / "apm.lock.yaml").read_text(encoding="utf-8"))
    contents = {pack.id: {"ref": pack.ref, "skills": set(), "agents": set()} for pack in packs}
    owners = {pack.owner: pack.id for pack in packs}
    for deployed in lock["deployments"]:
        if deployed["target"] == "mcp":
            continue
        _, kind, name, *_ = deployed["value"].split("/")
        contents[owners[deployed["active_owner"].lower()]][kind].add(name.removesuffix(".md") if kind == "agents" else name)
    return {pack: {"ref": c["ref"], "skills": sorted(c["skills"]), "agents": sorted(c["agents"])} for pack, c in contents.items()}


def catalog(args: argparse.Namespace) -> None:
    packs = load_packs(check_contents=False)
    print(f"Installing {len(packs)} packs into a temporary folder ...", flush=True)
    contents = read_contents(packs, args.verbose)
    file = HUB / "catalog.contents.json"
    for pack in packs:
        found = contents[pack.id]
        print(f"  {pack.name:<24} {len(found['skills']):>3} skills {len(found['agents']):>3} agents")
        if not found["skills"] and not pack.server:
            raise HubError(f"{pack.name} installed no skills. Check its path in catalog.yaml.")
    if args.update:
        save_contents(contents)
        print(f"Updated {file.name}.")
    elif not file.exists() or json.loads(file.read_text(encoding="utf-8")) != contents:
        raise HubError(f"{file.name} does not match what the packs install. Run: aisdlc catalog --update")
    else:
        print("The catalog is correct.")


def save_contents(contents: dict) -> None:
    (HUB / "catalog.contents.json").write_text(json.dumps(contents, indent=2) + "\n", encoding="utf-8", newline="\n")


def sync(args: argparse.Namespace) -> None:
    packs = load_packs()
    print(f"Checking {len(packs)} vendor packs ...", flush=True)
    updates, problems = [], []
    for pack in packs:
        try:
            update = vendors.find_update(pack)
        except HubError as error:
            problems.append(f"{pack.name}: {error}")
            print(f"  {pack.name:<24} {pack.version:<12} problem: {error}")
            continue
        if update:
            updates.append(update)
        news = f"-> {update.new.version} ({count(len(update.files), 'file')} changed)" if update else "up to date"
        print(f"  {pack.name:<24} {pack.version:<12} {news}")
    apply = bool(updates) and (args.yes or sys.stdin.isatty() and yes_or_no("\nMove the catalog to these versions? [Y/n] "))

    if apply:
        print("\nInstalling the new versions into a temporary folder ...", flush=True)
        done = []
        for update in updates:
            try:
                found = read_contents([update.new], args.verbose)[update.new.id]
                if not found["skills"] and not update.new.server:
                    raise HubError("the new version installs no skills. Its folders may have moved")
            except HubError as error:
                problems.append(f"{update.old.name} {update.new.version}: {error}")
                print(f"  {update.old.name}: left at {update.old.version}, {error}")
                continue
            update.new.skills, update.new.agents = found["skills"], found["agents"]
            done.append(update)
            print("\n".join([f"  {update.old.name} {update.new.version} installs", *(f"    {line}" for line in update.names())]))
        updates = done

    newest = {update.new.id: update.new for update in updates}
    after = [newest.get(pack.id, pack) for pack in packs]
    names = {pack.id: pack.name for pack in packs}
    same = [f"{kind} `{name}`: {', '.join(names[o] for o in owners)}" for kind, name, owners in clashes.find(after, {}, {})]
    if apply and updates:
        file = HUB / "catalog.yaml"
        file.write_text(vendors.edit_catalog(file.read_text(encoding="utf-8"), updates), encoding="utf-8", newline="\n")
        save_contents({pack.id: {"ref": pack.ref, "skills": pack.skills, "agents": pack.agents} for pack in after})
        print(f"\nUpdated catalog.yaml: {count(len(updates), 'pack')}. Review the changes and commit them:")
        print("\n".join(f"  {update.old.name}: {update.link}" for update in updates))
        print("Repositories get the new versions the next time you run deploy on them.")
    if args.report:
        Path(args.report).write_text(vendors.report(updates, problems, same), encoding="utf-8", newline="\n")
    if problems:
        raise SystemExit(1)


def bundle(args: argparse.Namespace) -> None:
    print(f"Making a bundle for {args.system}. This takes a few minutes and downloads a few hundred MB:", flush=True)
    bundles.make(load_packs(), args.system, Path(args.output).expanduser().resolve())
    print("Unzip it on the other machine and run aisdlc.py from there, as usual.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aisdlc", description="Deploy AI skills and agents into a repository.")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("deploy", help="choose skills and agents and install them into a repository")
    p.add_argument("harness", choices=sorted(HARNESSES))
    p.add_argument("path", help="local path of the repository")
    p.add_argument("--add", action="append", default=[], metavar="ID", help="install this without the menu (repeatable)")
    p.add_argument("--remove", action="append", default=[], metavar="ID", help="remove this without the menu (repeatable)")
    p.add_argument("--keep", action="append", default=[], metavar="NAME=ID", help="settle a name clash (ID can be 'repo')")
    p.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="answer a question of an MCP server")
    p.add_argument("--yes", action="store_true", help="no questions: reinstall what is already selected")
    p.add_argument("--dry-run", action="store_true", help="show the plan and stop")
    p.add_argument("-v", "--verbose", action="store_true", help="show everything APM prints")
    p.set_defaults(run=deploy)

    p = commands.add_parser("doctor", help="check the programs a repository's packs need, and install what is missing")
    p.add_argument("path", help="local path of the repository")
    p.add_argument("--yes", action="store_true", help="install what is missing without asking")
    p.set_defaults(run=doctor)

    p = commands.add_parser("sync", help="find newer versions of the vendor packs and update the catalog")
    p.add_argument("--yes", action="store_true", help="update the catalog without asking")
    p.add_argument("--report", metavar="FILE", help="write a summary for reviewers to this Markdown file")
    p.add_argument("-v", "--verbose", action="store_true", help="show everything APM prints")
    p.set_defaults(run=sync)

    p = commands.add_parser("bundle", help="make a zip for a machine that has no network")
    p.add_argument("--for", dest="system", choices=sorted(bundles.SYSTEMS), required=True, help="the system of that machine")
    p.add_argument("--output", default=".", metavar="FOLDER", help="where to put the zip (default: this folder)")
    p.set_defaults(run=bundle)

    p = commands.add_parser("catalog", help="check that every vendor pack still installs")
    p.add_argument("--update", action="store_true", help="save the list of skills and agents in each pack")
    p.add_argument("-v", "--verbose", action="store_true", help="show everything APM prints")
    p.set_defaults(run=catalog)

    args = parser.parse_args(argv)
    try:
        if offline.active() and args.run not in (deploy, doctor):
            raise HubError(f"This is a bundle for machines with no network. Run {args.command} where there is one, then make a new bundle.")
        offline.start()
        args.run(args)
    except HubError as error:
        print(f"\nError: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was changed.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
