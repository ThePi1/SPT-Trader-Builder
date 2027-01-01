"""The SPT versions the program knows, and which one it is making files for now.

Each version has a folder, data/games/<key>/, with all that differs between versions as data:
- game.json: its maps (ids, the server's names, the scenes), event items, how loot is drawn, more dropdown values
- database/: the game data shown when no SPT database folder is chosen (made by tools/bundle_database.py)
- traders.json: the traders the program lists
- server_models.json, vanilla_profile.json: what the server can load, and what the base game's quests use

One version is current at a time, in the whole program: ``use`` sets it where the program starts (main.py, and the
command line's Workspace), and everything else asks ``current``. What is read from a version's files is kept per version
(``per_version``), so changing the version never shows the last one's data.

To add a version: its folder, and its key in KEYS. What its quests have that others' don't is marked in the schema
(``since`` and ``until`` of schema.fields.Field and Spec).
"""

from functools import cached_property, wraps
from pathlib import Path

from core.jsonio import read_json
from core.paths import DATA_DIR

GAMES_DIR = DATA_DIR / "games"
KEYS = ("4.1", "5.0")  # oldest first
AUTO = "auto"  # the setting's value for: the version of the SPT database folder, else the newest


class UnknownVersion(ValueError):
	"""Not a version the program knows. The message can be shown as it is."""


class GameVersion:
	def __init__(self, key):
		self.key = key
		self.folder = GAMES_DIR / key
		self.order = KEYS.index(key)

	def __repr__(self):
		return f"GameVersion({self.key!r})"

	def file(self, name):
		return self.folder / name

	@property
	def database(self):
		"""The game data that comes with the program, laid out like SPT's own SPT_Data/database."""
		return self.folder / "database"

	@cached_property
	def facts(self):
		"""game.json (see the module's text)."""
		return read_json(self.folder / "game.json")

	@property
	def name(self):
		return f"SPT {self.key}"

	@property
	def spt(self):
		"""The exact SPT version its data was taken from (4.1.6)."""
		return self.facts["spt"]

	@property
	def maps(self):
		"""{map key: {id, server, folder, skip}}: the maps a raid can be on, as quests and zone files name them."""
		return self.facts["maps"]

	def has(self, since="", until=""):
		"""True if something that came with version `since` and went with version `until` is in this one ('': always)."""
		return (not since or self.order >= KEYS.index(since)) and (not until or self.order < KEYS.index(until))

	def is_client(self, client):
		"""True if a game with this version number (maps.mapdata.game_version) is this SPT version's, or can't be told."""
		return not client or client.startswith(self.facts["client"])


ALL = tuple(GameVersion(key) for key in KEYS)
NEWEST = ALL[-1]
_current = NEWEST


def get(key):
	for version in ALL:
		if version.key == str(key).strip():
			return version
	raise UnknownVersion(f"'{key}' isn't an SPT version this program knows ({', '.join(KEYS)}).")


def current():
	return _current


def use(version):
	"""Make files for this version (a GameVersion or its key) from now on."""
	global _current
	_current = version if isinstance(version, GameVersion) else get(version)
	return _current


def detect(database):
	"""The version of an SPT_Data/database folder, by what is in it, or None if it isn't one. (SPT 4.0 counts as 4.1:
	its files are the same where the program reads them.)"""
	if not database or not (Path(database) / "templates").is_dir():
		return None
	return get("5.0") if (Path(database) / "templates" / "questVariables.json").is_file() else get("4.1")


def of_client(client):
	"""The version whose game has this version number, or None."""
	return next((v for v in ALL if client and v.is_client(client)), None)


def choose(setting, database=None):
	"""The version to use: the one the setting names, or with AUTO the database folder's, else the newest."""
	setting = str(setting or AUTO).strip().lower()
	return (detect(database) or NEWEST) if setting == AUTO else get(setting)


def per_version(function):
	"""For a function without arguments that reads the current version's files: its answer, kept for each version."""
	kept = {}

	@wraps(function)
	def read():
		key = _current.key
		if key not in kept:
			kept[key] = function()
		return kept[key]

	return read
