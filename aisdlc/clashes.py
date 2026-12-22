"""Find skills or agents that would arrive twice, and apply the user's decision."""
from collections.abc import Callable

from .hub import HubError, Item

REPO = "repo"  # stands for something already in the target repository


def find(chosen: list[Item], existing: dict[str, set[str]], left_out: dict[str, set[str]]) -> list[tuple[str, str, list[str]]]:
    """Return (kind, name, owners) for every name with more than one owner. Case is ignored, as macOS and Windows do."""
    owners: dict[tuple[str, str], list[str]] = {}
    names: dict[tuple[str, str], str] = {}

    def add(kind: str, name: str, owner: str) -> None:
        key = (kind, name.casefold())
        names.setdefault(key, name)
        owners.setdefault(key, []).append(owner)

    for item in chosen:
        for skill in item.skills:
            if skill not in left_out.get(item.id, set()):
                add("skill", skill, item.id)
        for agent in item.agents:
            add("agent", agent, item.id)
    for kind in existing:
        for name in existing[kind]:
            if (kind, name.casefold()) in owners:
                add(kind, name, REPO)
    return [(kind, names[kind, key], who) for (kind, key), who in sorted(owners.items()) if len(who) > 1]


def resolve(chosen: list[Item], existing: dict[str, set[str]], decide: Callable[[str, str, list[str]], str]):
    """Ask decide(kind, name, owners) who wins each clash. Return (items to install, skills left out per item, choices)."""
    chosen = list(chosen)
    left_out: dict[str, set[str]] = {}
    choices: dict[str, str] = {}
    while found := find(chosen, existing, left_out):
        kind, name, owners = found[0]
        winner = decide(kind, name, owners)
        if winner not in owners or (REPO in owners and winner != REPO):
            raise HubError(f"'{winner}' cannot be kept for the {kind} '{name}'.")
        choices[f"{kind}:{name}"] = winner
        for item in [i for i in chosen if i.id in owners and i.id != winner]:
            matching = {s for s in item.skills if s.casefold() == name.casefold()} if kind == "skill" else set()
            dropped = left_out.get(item.id, set()) | matching
            # APM can leave out single skills of a pack, but not single agents.
            if item.mine or not matching or dropped >= set(item.skills):
                chosen.remove(item)
                left_out.pop(item.id, None)
            else:
                left_out[item.id] = dropped
    return chosen, left_out, choices
