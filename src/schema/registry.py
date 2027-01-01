"""Finding the spec for any item, and making new ones, as they are in the current SPT version (core.versions).

tasks.py, subtasks.py, rewards.py and quest.py describe every version's kinds and fields, with the versions some of them
came or went with. Everything else asks here, so it only sees what the current version has.
"""

from core import versions
from core.ids import new_id
from schema import profile, rewards, subtasks, tasks
from schema.fields import Spec, for_version, make
from schema.quest import QUEST

GROUPS = ("task", "subtask", "reward")
_EVERY = {
	"task": tasks.TASKS,
	"subtask": subtasks.SUBTASKS,
	"reward": rewards.REWARDS,
	"quest": {"quest": QUEST},
}


@versions.per_version
def _specs():
	version = versions.current()
	return {
		group: {kind: for_version(s, version, profile.timing_use(group, kind)) for kind, s in specs.items() if version.has(s.since, s.until)}
		for group, specs in _EVERY.items()
	}


def specs(group):
	"""{kind: its Spec} of a group."""
	return _specs()[group]


def quest_spec():
	return _specs()["quest"]["quest"]


def version_of(group, kind):
	"""The Spec of a kind the current version lacks but another has, else None."""
	return None if kind in specs(group) else _EVERY[group].get(kind)

# The key that says which kind an item is
KIND_KEY = {"task": "conditionType", "subtask": "conditionType", "reward": "type"}

# A generic spec for a kind the app has no spec for: everything is kept, nothing has a form.
def unknown_spec(group, kind):
	return Spec(group, kind, kind or "Unknown", (), {}, common=False, summary=lambda item, names: kind or "Unknown",
		note="A kind this app doesn't know. It is kept exactly as it is.")


def kind_of(item, group):
	return item.get(KIND_KEY[group]) if isinstance(item, dict) else None


def spec_for(group, kind):
	"""The spec of a kind, or a generic one if the app doesn't know the kind."""
	if group == "quest":
		return quest_spec()
	return specs(group).get(kind) or unknown_spec(group, kind)


def spec_of(item, group):
	return spec_for(group, kind_of(item, group))


def is_known(item, group):
	return group == "quest" or kind_of(item, group) in specs(group)


def new_item(group, kind):
	"""A new task / subtask / reward of this kind, with a new id."""
	item = make(spec_for(group, kind), new_id)
	return item


def kinds(group, common_only=False):
	"""The specs of a group in the order the Add menu lists them: the common kinds first."""
	found = list(specs(group).values())
	if common_only:
		found = [s for s in found if s.common]
	return sorted(found, key=lambda s: not s.common)
