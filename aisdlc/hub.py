"""What the hub offers: vendor packs (catalog.yaml) and your own skills and agents (my/)."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml import YAML

HUB = Path(__file__).resolve().parent.parent
MY_DIR = ".aisdlc/my"  # where own items are copied inside a target repo


class HubError(Exception):
    """A problem to show to the user without a traceback."""


@dataclass
class Item:
    """One line in the picker: a whole vendor pack, or one skill or agent of your own."""

    id: str
    name: str
    skills: list[str]
    agents: list[str]
    needs: list[dict] = field(default_factory=list)
    server: dict = field(default_factory=dict)  # how an agent starts it, for a pack that is a tool instead of skills
    setup: dict = field(default_factory=dict)  # a command to run once in every clone, and the file it creates
    git: str = ""
    ref: str = ""
    version: str = ""
    path: str = ""
    tag_prefix: str | None = "v"  # what comes before the number in version tags; None when the vendor has no such tags
    skip_tags: list[str] = field(default_factory=list)  # tags that sync must not offer
    source: Path | None = None  # set for own items only

    @property
    def mine(self) -> bool:
        return self.source is not None

    @property
    def owner(self) -> str:
        """The name APM gives this item in apm.lock.yaml, in lower case."""
        if self.mine:
            return f"./{MY_DIR}/{self.id.removeprefix('my/')}".lower()
        repo = re.sub(r"^https://github\.com/|\.git$", "", self.git)
        return "/".join(filter(None, [repo, self.path])).lower()


def _fill_version(value, version: str):
    """Replace {version} in the needs of a pack, so its program always matches the pack."""
    if isinstance(value, list):
        return [_fill_version(v, version) for v in value]
    if isinstance(value, dict):
        return {k: _fill_version(v, version) for k, v in value.items()}
    return value.replace("{version}", version) if isinstance(value, str) else value


def load_packs(hub: Path = HUB, check_contents: bool = True) -> list[Item]:
    contents_file = hub / "catalog.contents.json"
    contents = json.loads(contents_file.read_text(encoding="utf-8")) if contents_file.exists() else {}
    packs = []
    for raw in YAML(typ="safe").load((hub / "catalog.yaml").read_text(encoding="utf-8"))["packs"]:
        found = contents.get(raw["id"], {})
        if check_contents and found.get("ref") != raw["ref"]:
            raise HubError(f"catalog.contents.json is out of date for {raw['id']}. Run: aisdlc catalog --update")
        raw["version"] = str(raw["version"])  # YAML reads a date as a date
        raw["needs"] = _fill_version(raw.get("needs", []), raw["version"].removeprefix("v"))
        packs.append(Item(skills=found.get("skills", []), agents=found.get("agents", []), **raw))
    return packs


def load_mine(hub: Path = HUB) -> list[Item]:
    items = []
    for skill in sorted((hub / "my/skills").glob("*/SKILL.md")):
        name = skill.parent.name
        items.append(Item(id=f"my/skills/{name}", name=name, skills=[name], agents=[], source=skill.parent))
    for agent in sorted((hub / "my/agents").glob("*.md")):
        if agent.name != "README.md":
            items.append(Item(id=f"my/agents/{agent.stem}", name=agent.stem, skills=[], agents=[agent.stem], source=agent))
    return items
