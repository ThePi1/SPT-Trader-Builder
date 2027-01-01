"""Making quests written for one SPT version fit the current one (core.versions).

What differs, and what is done about it:
- keys the server has to have, that a quest lacks: added as a new quest has them (SPT 5.0 doesn't load a file with a quest
  that lacks one; most of them could be left out in 4.1)
- a key another version uses for the same thing: moved to this version's (zoneId, one zone, is zoneIds, a list, in 5.0)
- text the quest carries itself (5.0's "localization"): given back, to go in the locale file, as this program keeps it

Kinds of conditions and rewards the version lacks can't be converted: the checks (schema.validate) say so.
"""

import copy

from core.questtext import LOCALIZATION, own_text
from schema import registry, server
from schema.quest import TEXT_POINTER_KEYS
from schema.locale import quest_key


def items_of(quest):
	"""[(group, item)] of every condition, counter step and reward in a quest."""
	found = []
	conditions, rewards = quest.get("conditions"), quest.get("rewards")
	for tasks in conditions.values() if isinstance(conditions, dict) else ():
		for task in tasks if isinstance(tasks, list) else ():
			if not isinstance(task, dict):
				continue
			found.append(("task", task))
			counter = task.get("counter")
			steps = counter.get("conditions") if isinstance(counter, dict) else None
			found += [("subtask", step) for step in steps or () if isinstance(step, dict)] if isinstance(steps, list) else []
	for items in rewards.values() if isinstance(rewards, dict) else ():
		found += [("reward", item) for item in items if isinstance(item, dict)] if isinstance(items, list) else []
	return found


def misplaced_keys(item, group):
	"""[(key, the key this version has for it)] of the keys an item has that only other versions read."""
	return [(f.key, f.other) for f in registry.spec_of(item, group).gone if f.other and f.key in item and f.other not in item]


def as_kind(value, field):
	"""A value as this field has it: a list from one value and the other way round ('' when there are none)."""
	if field.kind == "list" and not isinstance(value, list):
		return [value] if value not in (None, "") else []
	if field.kind != "list" and isinstance(value, list):
		return value[0] if value else ""
	return value


def convert_quest(quest):
	"""(the quest for the current version, {language: {locale key: text}} it carried, [what was changed, in words]).
	The quest given is not changed."""
	quest = copy.deepcopy(quest)
	changes = []
	base, quest_id = registry.quest_spec().base, quest.get("_id", "")
	added = []
	for key, prop in server.record("Quest")["properties"].items():
		if prop["required"] and key in base and key not in quest:
			quest[key] = quest_key(quest_id, key) if key in TEXT_POINTER_KEYS else copy.deepcopy(base[key])
			added.append(key)
	conditions = quest.get("conditions")
	for key in base["conditions"] if isinstance(conditions, dict) else ():
		if key not in conditions:
			conditions[key] = []
			added.append(f"conditions.{key}")
	if added:
		changes.append(f"added {', '.join(added)}")
	moved = {}
	for group, item in items_of(quest):
		for old, new in misplaced_keys(item, group):
			value = item[old]
			if isinstance(value, list) and len(value) > 1:
				changes.append(f"{item.get('conditionType') or item.get('type')} {item.get('id')}: only the first of its {len(value)} {old} fits {new}")
			item[new] = as_kind(value, registry.spec_of(item, group).field(new))
			del item[old]
			moved[(old, new)] = moved.get((old, new), 0) + 1
	changes += [f"{old} is now {new} ({count}x)" for (old, new), count in moved.items()]
	texts = own_text(quest)
	if LOCALIZATION in quest:
		del quest[LOCALIZATION]
		changes.append("its own text goes in the locale file")
	return quest, texts, changes


def convert_quests(quests):
	"""({quest id: quest}, {language: {locale key: text}}, {quest id: [what was changed]} for the quests that were)."""
	converted, texts, changed = {}, {}, {}
	for quest_id, quest in quests.items():
		if not isinstance(quest, dict):
			converted[quest_id] = quest
			continue
		converted[quest_id], own, changes = convert_quest(quest)
		for language, entries in own.items():
			texts.setdefault(language, {}).update(entries)
		if changes:
			changed[quest_id] = changes
	return converted, texts, changed
