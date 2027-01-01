"""Everything the app creates must be valid and look like what the base game has."""

import pytest

from core import versions
from core.questtext import OWN_KEYS
from schema import locale, profile, registry, server, validate
from schema.choices import TASK_LIST_KEY
from schema.issues import errors
from schema.quest import make_quest


def kinds_of(group):
	"""[(SPT version, kind)] of every kind each version has."""
	found = []
	for version in versions.ALL:
		versions.use(version)
		found += [(version.key, kind) for kind in sorted(registry.specs(group))]
	versions.use("4.1")
	return found


def quest_with(task=None, timing="Finish", reward=None, reward_timing="Success"):
	quest = make_quest(name="Test", trader_id="54cb50c76803fa8b248b4571")
	if task is not None:
		quest["conditions"][TASK_LIST_KEY[timing]].append(task)
	if reward is not None:
		quest["rewards"][reward_timing].append(reward)
	return quest


def test_new_quest_has_no_errors(version):
	quest = make_quest(name="Test", trader_id="54cb50c76803fa8b248b4571")
	assert not errors(validate.validate_quest(quest))


def test_new_quest_text_keys_point_at_its_id():
	quest = make_quest()
	assert quest["name"] == f"{quest['_id']} name"
	from schema.quest import text_pointers_ok

	assert not text_pointers_ok(quest)


@pytest.mark.parametrize("key, kind", kinds_of("task"))
def test_new_task_is_valid(key, kind):
	versions.use(key)
	spec = registry.spec_for("task", kind)
	task = registry.new_item("task", kind)
	quest = quest_with(task, spec.default_timing())
	issues = validate.validate_quest(quest)
	assert not errors(issues), [str(i) for i in errors(issues)]


@pytest.mark.parametrize("key, kind", kinds_of("task"))
def test_new_task_has_only_keys_the_base_game_uses(key, kind):
	versions.use(key)
	spec = registry.spec_for("task", kind)
	used = profile.of("task", kind)
	if used is None:
		pytest.skip("kind not in the sample")
	extra = set(spec.base) - set(used["keys"]) - {"visibilityConditions", "counter"}
	assert not extra, extra


@pytest.mark.parametrize("key, kind", kinds_of("subtask"))
def test_new_subtask_is_valid_and_vanilla_like(key, kind):
	versions.use(key)
	spec = registry.spec_for("subtask", kind)
	sub = registry.new_item("subtask", kind)
	assert not server.check(sub, "QuestConditionCounterCondition")
	used = profile.of("subtask", kind)
	if used:
		assert not set(spec.base) - set(used["keys"])


@pytest.mark.parametrize("key, kind", kinds_of("reward"))
def test_new_reward_is_valid_and_vanilla_like(key, kind):
	versions.use(key)
	spec = registry.spec_for("reward", kind)
	reward = registry.new_item("reward", kind)
	quest = quest_with(reward=reward, reward_timing=spec.default_timing())
	assert not errors(validate.validate_quest(quest))
	used = profile.of("reward", kind)
	if used:
		assert not set(spec.base) - set(used["keys"]) - {"items"}


def test_is_hidden_is_written_as_the_game_writes_it_but_has_no_field_and_true_is_warned_about():
	"""Nothing reads isHidden: the game client's QuestReward has no such member and no SPT 4.1.6 server code reads it.
	"unknown" (Hidden until earned) is what hides a reward. So no form offers isHidden, a new reward still has it false
	(as 2,720 of the base game's rewards do), and a reward that sets it true is warned about."""
	from schema.issues import WARNING

	for kind, spec in registry.specs("reward").items():
		assert spec.field("isHidden") is None and spec.field("unknown") is not None, kind
		assert registry.new_item("reward", kind)["isHidden"] is False, kind
	reward = registry.new_item("reward", "Experience")
	reward["isHidden"] = True
	hidden = [i for i in validate.validate_quest(quest_with(reward=reward)) if i.path[-1:] == ("isHidden",)]
	assert len(hidden) == 1 and hidden[0].level == WARNING and '"unknown": true' in hidden[0].message
	reward["isHidden"] = False
	assert not [i for i in validate.validate_quest(quest_with(reward=reward)) if "isHidden" in i.path]


def test_no_base_game_reward_is_warned_about_for_is_hidden(vanilla_quests):
	issues = [i for quest_id, quest in vanilla_quests.items() for i in validate.validate_quest(quest, quest_id)]
	assert not [i for i in issues if i.path[-1:] == ("isHidden",)]


def test_is_key_is_written_as_the_game_writes_it_but_has_no_field():
	"""Nothing in the game reads isKey, so the form doesn't offer it; it stays a known key of a quest."""
	assert registry.quest_spec().field("isKey") is None and "isKey" in registry.quest_spec().known_keys()
	assert make_quest(name="Test")["isKey"] is False


def test_every_field_of_every_spec_is_known_to_the_server_models(version):
	"""A form field for a key the server ignores would do nothing in the game. (QuestName is the program's own.)"""
	records = {
		"task": "QuestCondition", "subtask": "QuestConditionCounterCondition", "reward": "Reward", "quest": "Quest",
	}
	missing = []
	for group, specs in [*((group, registry.specs(group)) for group in registry.GROUPS), ("quest", {"quest": registry.quest_spec()})]:
		props = server.record(records[group])["properties"]
		for spec in specs.values():
			for field in spec.fields:
				if field.key.split(".")[0] not in props and field.key not in OWN_KEYS:
					missing.append((group, spec.kind, field.key))
	assert not missing, missing


def test_locale_keys_of_a_new_quest():
	quest = make_quest(name="Test")
	keys = dict(locale.keys_for_quest(quest))
	assert f"{quest['_id']} name" in keys
	assert f"{quest['_id']} startedMessageText" not in keys
	assert f"{quest['_id']} startedMessageText" in dict(locale.keys_for_quest(quest, optional=True))
