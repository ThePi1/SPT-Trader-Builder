"""Describing the data: a Field is one key of a quest, task, reward, ...; a Spec is one kind
of thing (a Kills subtask, an Experience reward) made of fields.

Forms, the validator, the Schema Explorer and the defaults for new items are all made from these.
"""

import copy
from dataclasses import dataclass, field, replace
from typing import Callable

# Field kinds
TEXT = "text"  # one line of text
MULTILINE = "multiline"  # several lines of text
INT = "int"  # a whole number
NUMBER = "number"  # a number with decimals
BOOL = "bool"  # yes / no
CHOICE = "choice"  # one value from a list (a list name from choices.py, or (value, label) pairs)
REF = "ref"  # an id of something: an item, trader, quest, location, ... (see Field.ref)
LIST = "list"  # a list of text values; with choices, picked from them
IDLIST = "idlist"  # a list of ids (see Field.ref)
GROUPS = "groups"  # a list of lists of values (mods that must all be present together, ...)
OBJECT = "object"  # a small object with its own fields (see Field.fields)
REWARD_ITEMS = "reward_items"  # the list of parts of an Item / AssortmentUnlock reward
VISIBILITY = "visibility"  # "only show after these tasks": a list of {conditionType, id, target}
BODY_EFFECTS = "body_effects"  # a list of {"bodyParts": [...], "effects": [...]}: the body parts and the effects they must have
JSON = "json"  # anything else: edited as JSON text

# What an id field refers to (Field.ref)
ITEM, TRADER, QUEST, LOCATION, TASK, ACHIEVEMENT, CUSTOMIZATION, SKILL = (
	"item", "trader", "quest", "location", "task", "achievement", "customization", "skill",
)


@dataclass(frozen=True)
class Field:
	key: str  # the key in the JSON; "distance.value" reaches into an object
	label: str  # short, plain English, what the user sees
	kind: str = TEXT
	default: object = None  # the value for a new item (None: the spec's base decides)
	choices: object = ()  # a list name in choices.py, or a tuple of values / (value, label) pairs
	open: bool = False  # a choice field that also accepts values not in its list
	ref: str = ""  # for REF / IDLIST: what the id refers to
	advanced: bool = False  # rare: shown under "More"
	required: bool = False  # the server needs this key
	minimum: float = None
	maximum: float = None
	fields: tuple = ()  # for OBJECT: the fields inside
	help: str = ""  # a longer explanation, shown by a "?" next to the label
	found_help: str = ""  # for REWARD_ITEMS: what a "?" next to each part's Found in raid box says (none: no "?")
	since: str = ""  # the SPT version it came with ("5.0"; "": it was always there), for a key only newer versions read
	until: str = ""  # the SPT version it was gone in
	other: str = ""  # the key that holds this in the versions without this one (zoneId was one zone, zoneIds is a list)
	categories: bool = False  # for an item id list: the game also takes item categories here (only hasItemFromCategory does), so the search lists them


@dataclass(frozen=True)
class Spec:
	group: str  # quest, task, subtask, reward, reward_item
	kind: str  # the conditionType / reward type / "quest"
	label: str  # short, plain English
	fields: tuple  # the Fields with a control
	base: dict  # a new item: every key with its default, in the order they are written
	vanilla_timing_use: tuple = ()  # the lists the base game's quests put this kind in, most used first (tasks: Start / Finish / Fail, rewards: Success / Started / Fail). Only a note: nothing stops it sitting in another list. Empty: no base quest uses it. Filled in by the registry, from the version's profile
	managed: tuple = ()  # keys the app fills in itself (ids, the type): never shown as fields
	summary: Callable = None  # (item, names) -> text for the outline
	common: bool = True  # False: a less common kind: it is listed under "Less common" in the Add menu, after the others
	note: str = ""  # one plain sentence about the kind, for the Schema Explorer
	fresh_ids: tuple = ()  # more keys that get a new id when a new item is made ("counter.id")
	since: str = ""  # the SPT version it came with, and
	until: str = ""  # the one it was gone in, as for a Field
	gone: tuple = ()  # its fields other SPT versions have and this one lacks (filled in by the registry)

	def default_timing(self):
		"""The list a new item goes in when none is picked: the one the base game uses most, else Finish (Success for rewards)."""
		if self.vanilla_timing_use:
			return self.vanilla_timing_use[0]
		return "Success" if self.group == "reward" else "Finish"

	def field(self, key):
		for f in self.fields:
			if f.key == key:
				return f
		return None

	def known_keys(self):
		return set(self.base) | {f.key.split(".")[0] for f in self.fields} | set(self.managed)


def for_version(spec, version, timing_use=()):
	"""The spec as it is in one SPT version (core.versions.GameVersion): without the fields that version lacks, and their
	keys in a new item."""
	fields = tuple(f for f in spec.fields if version.has(f.since, f.until))
	gone = tuple(f for f in spec.fields if not version.has(f.since, f.until))
	lost = {f.key for f in gone} - {f.key for f in fields}
	base = {key: value for key, value in spec.base.items() if key not in lost}
	return replace(spec, fields=fields, base=base, gone=gone, vanilla_timing_use=tuple(timing_use))


def make(spec, new_id=None):
	"""A new item of this kind: a copy of the base, with a new id where the kind has one."""
	item = copy.deepcopy(spec.base)
	if new_id is not None:
		for key in (("id",) if "id" in item else ()) + tuple(spec.fresh_ids):
			set_path(item, key, new_id())
	return item


# --- reading and writing keys by path ("distance.value") -----------------------------

def get_path(data, key, default=None):
	for part in key.split("."):
		if not isinstance(data, dict) or part not in data:
			return default
		data = data[part]
	return data


def set_path(data, key, value):
	parts = key.split(".")
	for part in parts[:-1]:
		data = data.setdefault(part, {})
	data[parts[-1]] = value
