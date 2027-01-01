"""What the base game's quests of the current SPT version do: which keys, values and lists each kind is used with.

Read from the version's vanilla_profile.json (made by tools/profile_samples.py): the checks warn about anything unlike it,
the registry takes each kind's lists from it, and the Schema tab shows it.
"""

import json

from core import versions
from schema.choices import TASK_TIMING_OF


@versions.per_version
def kinds():
	"""{kind name: {count, where: {list: count}, keys: {key: {count, types, values}}}}."""
	with open(versions.current().file("vanilla_profile.json"), encoding="utf-8") as f:
		return json.load(f)["kinds"]


def of(group, kind):
	"""The profile of a kind (group 'quest', 'task', 'subtask' or 'reward'), or None when no base quest uses it."""
	return kinds().get("quest" if group == "quest" else f"{group}:{kind}")


def timing_use(group, kind):
	"""The lists the base game's quests put this kind in, most used first (tasks and subtasks: Start / Finish / Fail /
	Auto start; rewards: Success / Started / Fail). () when none uses it."""
	where = (of(group, kind) or {}).get("where") or {}
	names = sorted(where, key=lambda name: -where[name])
	return tuple(names if group == "reward" else (TASK_TIMING_OF.get(name, name) for name in names))
