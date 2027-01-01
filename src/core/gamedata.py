"""The game's own data (items, names, presets, traders, ...) read from an SPT database folder.

``GameData`` reads from the SPT_Data/database folder chosen in Settings; any file that folder
lacks (or every file, when none is chosen) comes from the copy bundled with the app for the current SPT version
(data/games/<version>/database, same layout; see core.versions). Files are read the first time they are needed.

Since SPT 5.0 the base game's quests carry their own text ("localization"), which the game shows over the locale's. It is
taken out of them here and put in ``locale`` (split_quest_text), so the rest of the program finds all text in one place.
"""

import logging
from functools import cached_property
from pathlib import Path

from core import versions
from core.jsonio import read_json
from core.questtext import quest_label, split_quest_text

log = logging.getLogger(__name__)

# Where each file sits inside a database folder
ITEMS = "templates/items.json"
QUESTS = "templates/quests.json"
HANDBOOK = "templates/handbook.json"
ACHIEVEMENTS = "templates/achievements.json"
CUSTOMIZATION = "templates/customization.json"
EQUIPMENT_PRESETS = "templates/defaultEquipmentPresets.json"
GLOBALS = "globals.json"
HIDEOUT_AREAS = "hideout/areas.json"
LANGUAGES = "locales/languages.json"


def locale_file(language):
	return f"locales/global/{language}.json"


def location_ids():
	"""{map key (bigmap, factory4_day, ...): the map's _id, as a quest's "location" gives it}, of the current SPT version."""
	return {key: entry["id"] for key, entry in versions.current().maps.items()}


# Where an SPT install keeps its database, under the game folder (SPT 4.1 and 5.0, then 4.0)
DATABASE_IN_GAME = ("SPT_Runtime/SPT_Data/database", "SPT_Data/database", "SPT/SPT_Data/database")


def database_in(game):
	"""The SPT_Data/database folder of the SPT install in a game folder, or None."""
	return next((Path(game) / sub for sub in DATABASE_IN_GAME if (Path(game) / sub).is_dir()), None) if game else None


_BUNDLED = object()


class GameData:
	def __init__(self, database_dir=None, language="en", fallback_dir=_BUNDLED):
		"""fallback_dir: where the files database_dir lacks come from (default: the current version's bundled copy; None: nowhere)."""
		if fallback_dir is _BUNDLED:
			fallback_dir = versions.current().database
		self.database_dir = Path(database_dir) if database_dir else None
		self.language = language or "en"
		self.fallback_dir = Path(fallback_dir) if fallback_dir else None
		self.references = None  # the reference files (core.references.References): what they know is added to the names and checks

	def path(self, relative):
		"""The file to read for a path inside the database folder, or None if neither folder has it."""
		for folder in (self.database_dir, self.fallback_dir):
			if folder is not None and (folder / relative).is_file():
				return folder / relative
		return None

	def read(self, relative, default=None):
		path = self.path(relative)
		if path is None:
			log.warning(f"Game data file not found: {relative}")
			return default
		return read_json(path)

	def source(self, relative):
		"""'yours', 'included' or 'missing': where a file is read from (for the Settings dialog)."""
		path = self.path(relative)
		if path is None:
			return "missing"
		return "yours" if self.database_dir is not None and path.is_relative_to(self.database_dir) else "included"

	# --- the files ---------------------------------------------------------------------

	@cached_property
	def items(self):
		"""{tpl: item template} (templates/items.json)."""
		return self.read(ITEMS, {})

	@cached_property
	def _quests_and_text(self):
		return split_quest_text(self.read(QUESTS, {}))

	@property
	def vanilla_quests(self):
		"""{quest id: quest} of the base game (templates/quests.json), without the text they carry (see locale)."""
		return self._quests_and_text[0]

	@cached_property
	def handbook(self):
		return self.read(HANDBOOK, {"Categories": [], "Items": []})

	@cached_property
	def achievements(self):
		return self.read(ACHIEVEMENTS, [])

	@cached_property
	def customization(self):
		return self.read(CUSTOMIZATION, {})

	@cached_property
	def equipment_presets(self):
		"""Vanilla equipment loadouts: [{Id, Name, Items, ...}]."""
		return self.read(EQUIPMENT_PRESETS, [])

	@cached_property
	def item_presets(self):
		"""Vanilla composite items: {preset id: {_id, _name, _parent, _items, _encyclopedia, ...}}."""
		return (self.read(GLOBALS, {}) or {}).get("ItemPresets", {})

	@cached_property
	def hideout_areas(self):
		return self.read(HIDEOUT_AREAS, [])

	@cached_property
	def languages(self):
		"""{code: name} of the languages the game has text for."""
		return self.read(LANGUAGES, {"en": "English"})

	@cached_property
	def locale(self):
		"""The text in the chosen language ({key: text}), the base quests' own among it; English where that language is
		missing."""
		text = self.read(locale_file(self.language))
		language = self.language
		if text is None and language != "en":
			language, text = "en", self.read(locale_file("en"))
		return self._with_quest_text(text or {}, language)

	def _with_quest_text(self, text, language):
		own = self._quests_and_text[1].get(language)
		return {**text, **own} if own else text

	def read_locale(self, language):
		return self._with_quest_text(self.read(locale_file(language), {}), language)

	@cached_property
	def traders(self):
		"""{trader id: name}, from the app's own list for this SPT version (traders.json). The name is the trader's nickname in
		the chosen language where the locale has it. A trader that is not in that list can still be used by id."""
		return {
			trader_id: self.locale.get(f"{trader_id} Nickname") or name
			for name, trader_id in read_json(versions.current().file("traders.json")).items()
		}

	@cached_property
	def locations(self):
		"""{location id (as quests use it): name}. 'any' means any location."""
		names, keys = {"any": "Any"}, {}
		for name, location_id in location_ids().items():
			if location_id not in names:
				names[location_id] = self.locale.get(f"{location_id} Name") or name
				keys[location_id] = name
		same = [name for name in names.values()]
		for location_id, name in list(names.items()):  # (the game calls both Factory maps "Factory": tell them apart by the end of their key)
			if same.count(name) > 1:
				names[location_id] = f"{name} ({keys[location_id].rpartition('_')[2]})"
		return names

	@cached_property
	def map_keys(self):
		"""{map key: name}: the maps as a raid names them (bigmap, factory4_day, ...), which is what Location conditions
		and quest zone files use. Two keys of one map (Sandbox, Sandbox_high) are told apart by the key."""
		names = {}
		for key, location_id in location_ids().items():
			name = self.locations.get(location_id) or key
			names[key] = name if name not in names.values() else f"{name} ({key})"
		return names

	# --- names -------------------------------------------------------------------------

	def item_name(self, tpl):
		"""An item's name in the chosen language, else its internal name, else ''."""
		name = self.locale.get(f"{tpl} Name")
		if name:
			return name
		item = self.items.get(tpl)
		if item and item.get("_name"):
			return item["_name"]
		return self.references.item_name(tpl) if self.references is not None else ""

	def quest_name(self, quest_id):
		name = self.locale.get(f"{quest_id} name")
		if name:
			return name
		quest = self.vanilla_quests.get(quest_id)
		if quest_label(quest):
			return quest_label(quest)
		return self.references.quest_name(quest_id) if self.references is not None else ""

	def trader_name(self, trader_id):
		return self.traders.get(trader_id) or (self.references.trader_name(trader_id) if self.references is not None else "")

	# --- what is known (the game's data, and the reference files) ----------------------------
	def all_traders(self):
		"""{trader id: name}: the app's list, then the traders in the reference files."""
		if self.references is None:
			return self.traders
		merged = dict(self.traders)
		for trader_id, name, _source in self.references.trader_rows():
			merged.setdefault(trader_id, name)
		return merged

	def knows_trader(self, trader_id):
		return trader_id in self.traders or (self.references is not None and self.references.knows_trader(trader_id))

	def knows_item(self, tpl):
		return tpl in self.items or (self.references is not None and self.references.knows_item(tpl))

	def quest_source(self, quest_id):
		"""Where a quest that is not in the open file comes from: 'the base game', the name of the reference file, or ''."""
		if quest_id in self.vanilla_quests:
			return "the base game"
		if self.references is not None and self.references.knows_quest(quest_id):
			return self.references.index["quests"][quest_id][1]
		return ""

	def knows_quest(self, quest_id):
		return quest_id in self.vanilla_quests or (self.references is not None and self.references.knows_quest(quest_id))
