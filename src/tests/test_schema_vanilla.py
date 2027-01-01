"""The schema against the base game's own files: nothing the game ships may be an error."""

import pytest

from core.gamedata import GameData
from schema import registry, server, validate
from schema.issues import ERROR, errors


@pytest.fixture
def game(version):
	"""The base game's quests and text, of every SPT version."""
	return GameData(None, "en")


# 5.0 kept some of its older quests' steps with zoneId, which its client doesn't read any more
OLD_ZONES = 8


def test_vanilla_quests_have_no_errors(game, version):
	issues = errors(validate.validate_quests(game.vanilla_quests, game.locale))
	old = [i for i in issues if i.path[-1] == "zoneId" and "only 'zoneIds'" in i.message]
	assert len(old) == (OLD_ZONES if version.key == "5.0" else 0)
	assert len(issues) == len(old), "\n".join(str(i) for i in issues if i not in old)


def test_vanilla_quests_only_have_the_known_oddities(vanilla_quests, vanilla_locale):
	# the base game reuses a few ids inside one quest, and SPT 4.1.6's English text lacks one task's line (Last Spurt -
	# Pioneer's "Locate and obtain the second game disk on Reserve", which 4.0.13 had); nothing else should be reported
	issues = validate.validate_quests(vanilla_quests, vanilla_locale)
	last_spurt_pioneer = "686531bc87eb213a8e078e99"
	other = [i for i in issues if "used twice" not in i.message and not (i.path[0] == last_spurt_pioneer and "no text" in i.message)]
	assert not other, "\n".join(str(i) for i in other[:10])


def test_vanilla_assort_loads(vanilla_assort):
	assert not server.check_record(vanilla_assort, "TraderAssort")


def test_every_vanilla_task_is_a_known_kind(game):
	unknown = set()
	for quest in game.vanilla_quests.values():
		for tasks in quest["conditions"].values():
			for task in tasks:
				if not registry.is_known(task, "task"):
					unknown.add(task["conditionType"])
				for sub in (task.get("counter") or {}).get("conditions", []):
					if not registry.is_known(sub, "subtask"):
						unknown.add("subtask " + sub["conditionType"])
		for rewards in quest["rewards"].values():
			for reward in rewards:
				if not registry.is_known(reward, "reward"):
					unknown.add("reward " + reward["type"])
	assert not unknown, unknown


def test_vanilla_timing_use_is_exactly_what_the_base_quests_do(game):
	"""(The registry reads it from vanilla_profile.json: this fails when that is older than the quests.)"""
	from schema.choices import TASK_TIMING_OF

	seen = {"task": {}, "subtask": {}, "reward": {}}  # kind -> the lists the base game puts it in
	for quest in game.vanilla_quests.values():
		for list_key, tasks in quest["conditions"].items():
			for task in tasks:
				seen["task"].setdefault(task["conditionType"], set()).add(TASK_TIMING_OF[list_key])
				for sub in (task.get("counter") or {}).get("conditions", []):
					seen["subtask"].setdefault(sub["conditionType"], set()).add(TASK_TIMING_OF[list_key])
		for list_key, rewards in quest["rewards"].items():
			for reward in rewards:
				seen["reward"].setdefault(reward["type"], set()).add(list_key)
	wrong = {}
	for group in registry.GROUPS:
		for kind, spec in registry.specs(group).items():
			if set(spec.vanilla_timing_use) != seen[group].get(kind, set()):
				wrong[f"{group} {kind}"] = (spec.vanilla_timing_use, sorted(seen[group].get(kind, ())))
	assert not wrong, wrong
