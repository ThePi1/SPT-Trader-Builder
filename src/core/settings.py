"""The app's settings, kept in data/settings.ini.

Every setting is declared once in ``SETTINGS``. ``Settings.save`` rewrites only the lines of
values that changed, so comments and the order of the file are kept.
"""

import os
import re
from configparser import ConfigParser, Error as ConfigParserError
from dataclasses import dataclass
from pathlib import Path

from core import versions
from core.paths import APP_DIR, SETTINGS_FILE

_TRUE_WORDS = ("1", "yes", "true", "on")
_FALSE_WORDS = ("0", "no", "false", "off")


def parse_bool(text):
	"""'true'/'on'/'yes'/'1' -> True and 'false'/'off'/'no'/'0' -> False (any case), else ValueError."""
	word = str(text).strip().lower()
	if word in _TRUE_WORDS:
		return True
	if word in _FALSE_WORDS:
		return False
	raise ValueError(f"not a true/false value: {text!r}")


def parse_int(text):
	"""'500' -> 500 for a list limit; ValueError if it isn't a whole number from MIN_LIMIT to MAX_LIMIT."""
	try:
		number = int(str(text).strip())
	except ValueError:
		raise ValueError(f"not an integer: {text!r}") from None
	if not MIN_LIMIT <= number <= MAX_LIMIT:
		raise ValueError(f"must be between {MIN_LIMIT} and {MAX_LIMIT}")
	return number


def parse_version(text):
	"""'auto' or an SPT version the program knows ('5.0'), any case; ValueError for anything else. Empty: auto."""
	value = str(text).strip().lower() or versions.AUTO
	if value != versions.AUTO:
		versions.get(value)
	return value


MOST_MULTIPLIER = 100.0  # the largest loot multiplier a map can be given


def parse_multipliers(text):
	"""'bigmap=3, woods=2.5' -> {"bigmap": 3.0, "woods": 2.5}: a map's loot multiplier where it differs from SPT's (the
	map keys as SPT's configs/location.json has them, lower case). Empty text: none. ValueError if an entry is odd."""
	found = {}
	for part in str(text).split(","):
		if not part.strip():
			continue
		name, equals, number = part.partition("=")
		name = name.strip().lower()
		if not equals or not re.fullmatch(r"[a-z0-9_]+", name):
			raise ValueError(f"not a map=number list: {part.strip()!r}")
		try:
			value = float(number.strip())
		except ValueError:
			value = -1.0
		if not 0.0 <= value <= MOST_MULTIPLIER:  # (a nan isn't either)
			raise ValueError(f"{name}: must be a number from 0 to {MOST_MULTIPLIER:g}")
		found[name] = value
	return found


def format_multipliers(values):
	"""{map: multiplier} as settings.ini has it: 'bigmap=3, woods=2.5' (by map)."""
	return ", ".join(f"{name}={float(value):g}" for name, value in sorted(values.items()))


def map_multipliers(settings, key):
	"""{map: multiplier} of a multipliers setting of these settings ({} when there are none, or they can't be read)."""
	try:
		return parse_multipliers(getattr(settings, key, "") or "")
	except ValueError:
		return {}


def parse_value(setting, text):
	if setting.kind == "bool":
		return parse_bool(text)
	if setting.kind == "int":
		return parse_int(text)
	if setting.kind == "version":
		return parse_version(text)
	if setting.kind == "multipliers":
		return format_multipliers(parse_multipliers(text))
	return text.strip()


@dataclass(frozen=True)
class Setting:
	section: str
	key: str
	kind: str  # "bool", "int" (a whole number from MIN_LIMIT up), "text", "path" (a file or folder; relative means relative to the program folder), "url", "multipliers" (map=number, ...), "version" (an SPT version, or auto)
	default: object


MIN_LIMIT, MAX_LIMIT = 10, 100000  # how many entries a list may be set to show

SETTINGS = (
	Setting("general", "debug_logging", "bool", False),
	Setting("general", "copy_locale_to_all_languages", "bool", False),
	Setting("general", "save_asks_for_file", "bool", False),
	Setting("general", "load_last_files", "bool", True),
	Setting("general", "enable_debug_options", "bool", False),
	Setting("data", "game_version", "version", versions.AUTO),  # the SPT version files are made for (core.versions.choose; read at start)
	Setting("data", "database_folder", "path", ""),
	Setting("data", "language", "text", "en"),
	Setting("defaults", "quest_icon", "text", "/files/quest/icon/6137505384aedf00fa17b651.jpg"),
	Setting("defaults", "side", "text", "Pmc"),
	Setting("defaults", "trader", "text", ""),
	Setting("display", "show_all_fields", "bool", False),
	Setting("display", "show_json_preview", "bool", True),
	Setting("display", "mark_uncommon_fields", "bool", True),
	Setting("display", "problems_collapsed", "bool", True),  # (set by the Problems header, not in the dialog)
	Setting("display", "software_3d", "bool", False),  # the Zones tab's 3D view without the graphics card (read at start)
	Setting("lists", "locale_max_entries", "int", 5000),  # the Locale tab
	Setting("lists", "lookup_max_rows", "int", 2000),  # ID Lookup, and the pickers that search for an id
	Setting("lists", "problems_max_shown", "int", 1000),  # the Problems list under the quests
	Setting("lists", "explorer_max_problems", "int", 500),  # the results of Schema > Check file
	Setting("loot", "loose_loot_multipliers", "multipliers", ""),  # maps whose looseLootMultiplier differs from SPT's (the Loot page's chances)
	Setting("loot", "container_loot_multipliers", "multipliers", ""),  # ... and staticLootMultiplier
	Setting("updates", "version_file", "path", "data/version.txt"),
	Setting("updates", "version_url", "url", "https://raw.githubusercontent.com/ThePi1/SPT-Trader-Builder/main/src/data/version.txt"),
	Setting("updates", "project_url", "url", "https://github.com/ThePi1/SPT-Trader-Builder"),
)
BY_KEY = {s.key: s for s in SETTINGS}


class SettingsError(Exception):
	"""settings.ini is unreadable or has a bad entry. The message can be shown to the user as-is."""


class Settings:
	"""The current settings. Each one is an attribute: ``settings.debug_logging`` (a bool),
	``settings.database_folder`` (text), ...  A missing entry has its default."""

	def __init__(self, values=None, path=None):
		self.path = path
		for setting in SETTINGS:
			setattr(self, setting.key, setting.default)
		for key, value in (values or {}).items():
			setattr(self, key, value)

	@classmethod
	def load(cls, path=None):
		path = Path(path or SETTINGS_FILE)
		parser = ConfigParser(interpolation=None)  # (a % in a URL is not a reference)
		try:
			read = parser.read(path, encoding="utf-8")
		except ConfigParserError as e:
			raise SettingsError(f"There is a problem with the settings file:\n{path}\n\n{e}") from e
		if not read:
			return cls(path=path)  # no file yet: every setting has its default
		values = {}
		for setting in SETTINGS:
			text = parser.get(setting.section, setting.key, fallback=None)
			if text is None:
				continue
			try:
				values[setting.key] = parse_value(setting, text)
			except ValueError as e:
				raise SettingsError(f"There is a problem with the settings file:\n{path}\n\n{setting.key}: {e}") from e
		return cls(values, path=path)

	def values(self):
		"""Every setting as {key: value}."""
		return {s.key: getattr(self, s.key) for s in SETTINGS}

	def resolve(self, key):
		"""The full path of a path setting (relative paths are relative to the program folder), or None if empty."""
		text = str(getattr(self, key) or "").strip()
		if not text:
			return None
		path = Path(text)
		return path if path.is_absolute() else APP_DIR / path

	def update(self, values):
		"""Check new {key: value} settings, save them to the file and apply them.

		Raises ValueError (nothing changed) if a value is bad, OSError if the file can't be written.
		"""
		errors = validate(values)
		if errors:
			raise ValueError("; ".join(f"{key}: {message}" for key, message in errors.items()))
		changed = {key: value for key, value in values.items() if getattr(self, key) != value}
		if self.path is not None and changed:
			save(self.path, changed)
		for key, value in changed.items():
			setattr(self, key, value)
		return changed


def validate(values):
	"""{key: message} for each bad value in a {key: value} dict (empty if all are fine)."""
	errors = {}
	for key, value in values.items():
		setting = BY_KEY.get(key)
		if setting is None:
			errors[key] = "Unknown setting."
		elif setting.kind == "bool":
			if not isinstance(value, bool):
				errors[key] = "Must be true or false."
		elif setting.kind == "int":
			if isinstance(value, bool) or not isinstance(value, int) or not MIN_LIMIT <= value <= MAX_LIMIT:
				errors[key] = f"Must be an integer from {MIN_LIMIT} to {MAX_LIMIT}."
		elif "\n" in str(value) or "\r" in str(value):
			errors[key] = "Must be a single line."
		elif setting.kind == "url" and not re.fullmatch(r"https?://\S+", str(value).strip()):
			errors[key] = "Must be a web address starting with http:// or https://"
		elif setting.kind == "version":
			try:
				parse_version(value)
			except ValueError as e:
				errors[key] = str(e)
		elif setting.kind == "multipliers":
			try:
				parse_multipliers(value)
			except ValueError as e:
				errors[key] = f"{e}."
	return errors


def to_text(key, value):
	return ("true" if value else "false") if BY_KEY[key].kind == "bool" else str(value)


def limit(settings, key):
	"""The list limit setting `key` of these settings (its default if there are none, or they lack it)."""
	value = getattr(settings, key, None)
	return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else BY_KEY[key].default


# --- writing settings.ini without losing its comments ---------------------------------

_SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_KEY_RE = re.compile(r"^(?P<key>[^=:\s#;\[][^=:]*?)(?P<sep>\s*[=:]\s*)(?P<value>.*)$")


def update_ini_text(text, values):
	"""settings.ini text with the given {key: value} settings changed.

	Only the lines of the changed keys are touched: comments, blank lines, other entries and
	the file's line endings stay as they are. A key that isn't in the file yet is added at the
	end of its section (creating the section if needed).
	"""
	eol = "\r\n" if "\r\n" in text else "\n"
	pending = {key: to_text(key, value) for key, value in values.items()}
	out = []
	section = None
	skipping_continuation = False
	for line in text.splitlines(keepends=True):
		if skipping_continuation:
			# an indented line after a value continues it: drop it along with the old value
			if line.strip() and line[0] in " \t":
				continue
			skipping_continuation = False
		body = line.rstrip("\r\n")
		ending = line[len(body) :]
		m = _SECTION_RE.match(body)
		if m:
			section = m.group(1)
		else:
			m = _KEY_RE.match(body)
			if m:
				key = m.group("key").strip().lower()
				if key in pending and BY_KEY[key].section == section:
					line = f"{m.group('key')}{m.group('sep')}{pending.pop(key)}{ending or eol}"
					skipping_continuation = True
		out.append(line)

	for key in [s.key for s in SETTINGS if s.key in pending]:
		want = BY_KEY[key].section
		start = None
		for i, line in enumerate(out):
			m = _SECTION_RE.match(line.rstrip("\r\n"))
			if m and m.group(1) == want:
				start = i
		if start is None:
			if out and not out[-1].endswith(("\n", "\r")):
				out[-1] += eol
			out += [eol, f"[{want}]{eol}"]
			start = len(out) - 1
		end = start  # (the last non-blank line of the section)
		for i in range(start + 1, len(out)):
			if _SECTION_RE.match(out[i].rstrip("\r\n")):
				break
			if out[i].strip():
				end = i
		if not out[end].endswith(("\n", "\r")):
			out[end] += eol
		out.insert(end + 1, f"{key} = {pending.pop(key)}{eol}")
	return "".join(out)


def default_ini_text(template=""):
	"""settings.ini text with every setting at its default (SETTINGS), for the program as it is shipped
	(tools/build.py): the template's comments, sections and order are kept, each setting it has is set to its default,
	any other entry is dropped, and the settings it lacks are added. So none of the values of whoever builds it go with
	it; only the template's comments do."""
	eol = "\r\n" if "\r\n" in template else "\n"
	defaults = {s.key: s.default for s in SETTINGS}
	out = []
	section = None
	written = set()
	dropping = False
	for line in template.splitlines(keepends=True):
		if dropping:
			if line.strip() and line[0] in " \t":  # (a value continued on the next line goes with it)
				continue
			dropping = False
		body = line.rstrip("\r\n")
		ending = line[len(body) :] or eol
		m = _SECTION_RE.match(body)
		if m:
			section = m.group(1)
		else:
			m = _KEY_RE.match(body)
			if m:
				key = m.group("key").strip().lower()
				dropping = True
				if key not in BY_KEY or BY_KEY[key].section != section or key in written:
					continue
				written.add(key)
				line = f"{m.group('key')}{m.group('sep')}{to_text(key, defaults[key])}{ending}"
		out.append(line)
	text = "".join(out)
	missing = {key: value for key, value in defaults.items() if key not in written}
	return update_ini_text(text, missing) if missing else text


def save(path, values):
	"""Write {key: value} settings into the settings file (see update_ini_text)."""
	path = Path(path)
	try:
		with open(path, encoding="utf-8", newline="") as f:
			text = f.read()
	except FileNotFoundError:
		text = ""
	new_text = update_ini_text(text, values)
	tmp_path = path.with_name(path.name + ".tmp")
	try:
		with open(tmp_path, "w", encoding="utf-8", newline="") as f:
			f.write(new_text)
		os.replace(tmp_path, path)
	finally:
		if tmp_path.exists():
			tmp_path.unlink()
