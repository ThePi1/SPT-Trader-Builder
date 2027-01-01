"""A quest: its own keys. Tasks, rewards and text are described in tasks.py, rewards.py and locale.py."""

from core.ids import new_id
from core.questtext import quest_label
from schema.fields import BOOL, CHOICE, INT, JSON, LIST, REF, TEXT, TRADER, Field, Spec
from schema.locale import QUEST_TEXT_KEYS, quest_key

DEFAULT_ICON = "/files/quest/icon/6137505384aedf00fa17b651.jpg"

# Keys that point at the quest's locale text: always "<quest id> <key>"
TEXT_POINTER_KEYS = QUEST_TEXT_KEYS

QUEST_FIELDS = (  # (QuestName: this program's own; SPT 5.0 took it out of its quests, and its server ignores it)
	Field("QuestName", "Name (internal)", TEXT, "New quest", required=True),
	Field("traderId", "Trader", REF, ref=TRADER, required=True),
	Field("location", "Map", CHOICE, "any", choices="locations", open=True, required=True),
	Field("type", "Kind", CHOICE, "Completion", choices="quest_types", open=True, required=True),
	Field("side", "Available to", CHOICE, "Pmc", choices="sides", open=True, required=True),
	Field("image", "Icon", TEXT, DEFAULT_ICON, required=True),
	Field("restartable", "Can be redone", BOOL, False),
	Field("secretQuest", "Secret", BOOL, False),
	Field("instantComplete", "Completes instantly", BOOL, False, advanced=True),
	Field("canShowNotificationsInGame", "Show notifications", BOOL, True, advanced=True),
	Field("status", "Starting state", INT, 0, advanced=True, minimum=0),
	Field("gameModes", "Arena game modes", LIST, [], advanced=True),
	Field("progressSource", "Progress source", CHOICE, "eft", choices=("eft", "arena"), open=True, advanced=True),
	Field("acceptanceAndFinishingSource", "Accept/finishing source", CHOICE, "eft", choices=("eft", "arena", "all"), open=True, advanced=True),
	Field("arenaLocations", "Arena maps", LIST, [], advanced=True),
	Field("rankingModes", "Arena ranking modes", LIST, [], advanced=True),
	Field("dialogueId", "Dialogue id", TEXT, "", advanced=True),
	Field("isStoryQuest", "Story quest", BOOL, since="5.0", advanced=True),
	Field("notDisplayedQuest", "Not shown", BOOL, since="5.0", advanced=True),
	Field("inBufferZoneOnly", "In buffer zone only", BOOL, since="5.0", advanced=True),
)

# A new quest: the keys most of the base game's quests have, in their order (alphabetical)
BASE = {
	"QuestName": "New quest",
	"_id": "",
	"acceptPlayerMessage": "",
	"acceptanceAndFinishingSource": "eft",
	"arenaLocations": [],
	"canShowNotificationsInGame": True,
	"changeQuestMessageText": "",
	"completePlayerMessage": "",
	"conditions": {"AvailableForFinish": [], "AvailableForStart": [], "Fail": []},
	"declinePlayerMessage": "",
	"description": "",
	"failMessageText": "",
	"gameModes": [],
	"image": DEFAULT_ICON,
	"instantComplete": False,
	# isKey does nothing in SPT 4.1.6, so it has no form field: the client never reads it, and the server only holds it
	# (5.0's doesn't load a quest without it).
	# It is kept here because every base game quest has it (always false). The client does read "KeyQuest" (a star icon in
	# the quest list), which no base game quest sets; that is from the decompiled code, not tried in game.
	"isKey": False,
	"location": "any",
	"name": "",
	"note": "",
	"progressSource": "eft",
	"rankingModes": [],
	"restartable": False,
	"rewards": {"Fail": [], "Started": [], "Success": []},
	"secretQuest": False,
	"side": "Pmc",
	"startedMessageText": "",
	"status": 0,
	"successMessageText": "",
	"traderId": "",
	"type": "Completion",
}

QUEST = Spec(
	"quest", "quest", "Quest", QUEST_FIELDS, BASE,
	managed=("_id", "conditions", "rewards") + TEXT_POINTER_KEYS,
	summary=lambda item, names: quest_label(item, "(unnamed quest)"),
	note="A quest, given by a trader. This holds conditions and rewards.",
)


def make_quest(quest_id=None, name="New quest", trader_id="", defaults=None):
	"""A new quest with its text keys filled in. defaults ({key: value}) overrides the base
	(for example the icon and side chosen in Settings)."""
	quest = {key: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for key, v in BASE.items()}
	quest["conditions"] = {"AvailableForFinish": [], "AvailableForStart": [], "Fail": []}
	quest["rewards"] = {"Fail": [], "Started": [], "Success": []}
	quest.update(defaults or {})
	quest_id = quest_id or new_id()
	quest["_id"] = quest_id
	quest["QuestName"] = name
	quest["traderId"] = trader_id
	for key in TEXT_POINTER_KEYS:
		quest[key] = quest_key(quest_id, key)
	return quest


def text_pointers_ok(quest):
	"""[(key, value)] of text pointer keys that are not '<quest id> <key>' (the game then shows the wrong text)."""
	quest_id = quest.get("_id", "")
	return [(k, quest.get(k)) for k in TEXT_POINTER_KEYS if k in quest and quest[k] != quest_key(quest_id, k)]
