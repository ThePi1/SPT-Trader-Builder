"""WTT-CommonLib's quest side and date files, and quest images, for the command line: a spec's "onlyFor" and "dates",
`quest show` reading them back, `check` flagging bad values, and what `package` writes. No Qt.

From WTT-ServerCommonLib's WTTCustomQuestService (CreateCustomQuests), checked in its source:
- db/CustomQuests/QuestSideData.json (or .jsonc): {"usecOnlyQuests": [quest id, ...], "bearOnlyQuests": [...]}, both
  required (the file isn't read without them). The ids are added to the server's quest config lists, which keep a
  quest from the other faction; an id that isn't a valid id is skipped with a warning. A quest's own "side" doesn't.
- db/CustomQuests/QuestTimeData.json (or .jsonc): {quest id: {"StartMonth", "StartDay", "EndMonth", "EndDay"}}. When the
  server starts outside a quest's window the quest isn't loaded at all; a window ending before it starts spans the new
  year. Each date is made with `new DateTime(this year, month, day)`, so an impossible one (a 13th month, 31 April,
  29 February in most years) throws while the trader's quests load.
- db/CustomQuests/<trader>/Images/*.png|jpg|jpeg|bmp|gif: each served at /files/quest/icon/<file name without its
  extension>, which a quest's "image" names (the server drops the extension when it looks an image up).
"""

import calendar
import shutil
from pathlib import Path, PurePosixPath

from core.ids import is_id
from core.questtext import quest_label
from schema.issues import ERROR, WARNING

SIDE_FILE, TIME_FILE = "QuestSideData.json", "QuestTimeData.json"
SIDES = {"usec": "usecOnlyQuests", "bear": "bearOnlyQuests"}
TIME_KEYS = ("StartMonth", "StartDay", "EndMonth", "EndDay")
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
ICON_ROUTE = "/files/quest/icon/"


def empty_side():
	return {"usecOnlyQuests": [], "bearOnlyQuests": []}


# --- what a spec says ------------------------------------------------------------------------------------------

def window_problems(window):
	"""[(level, text)] of a date window ({StartMonth, StartDay, EndMonth, EndDay})."""
	if not isinstance(window, dict):
		return [(ERROR, "must be an object: {\"StartMonth\", \"StartDay\", \"EndMonth\", \"EndDay\"}")]
	found = []
	for key in window:
		if key not in TIME_KEYS:
			near = next((k for k in TIME_KEYS if k.lower() == str(key).lower()), None)
			found.append((ERROR, f"{key} isn't read" + (f" (write it {near}: the server's names are case sensitive)" if near else f" (the keys are {', '.join(TIME_KEYS)})")))
	numbers = {}
	for key in TIME_KEYS:
		value = window.get(key)
		if isinstance(value, bool) or not isinstance(value, int):
			found.append((ERROR, f"{key} must be a whole number" + (" (missing: read as 0, which isn't a date)" if value is None else "")))
		else:
			numbers[key] = value
	for side in ("Start", "End"):
		month, day = numbers.get(f"{side}Month"), numbers.get(f"{side}Day")
		if month is None or day is None:
			continue
		if not 1 <= month <= 12:
			found.append((ERROR, f"{side}Month {month} isn't a month (1 to 12): the server fails loading the trader's quests"))
		elif month == 2 and day == 29:
			found.append((ERROR, f"{side} 29 February doesn't exist in most years: the server fails loading the trader's quests then (use the 28th or 1 March)"))
		elif not 1 <= day <= calendar.monthrange(2027, month)[1]:
			found.append((ERROR, f"{side}Day {day} isn't a day of month {month}: the server fails loading the trader's quests"))
	return found


def parse(spec, ws=None, problems=None):
	"""(the faction only it is for: "usec", "bear" or None, its date window or None) of a spec's "onlyFor" and "dates".
	problems (cli.spec._Problems) is told what is wrong, ws is checked for the files they go in."""
	only = spec.get("onlyFor")
	dates = spec.get("dates")
	if only is not None:
		if not isinstance(only, str) or only.lower() not in SIDES:
			if problems is not None:
				problems.add("onlyFor", "must be \"usec\" or \"bear\" (the faction the quest is only for), or null")
			only = None
		else:
			only = only.lower()
			if problems is not None and ws is not None and ws.questside is None:
				problems.add("onlyFor", "the project names no quest side file: set \"questside\" in the project file (the mod's db/CustomQuests/QuestSideData.json)")
	if dates is not None:
		bad = window_problems(dates)
		if bad and problems is not None:
			for _level, text in bad:
				problems.add("dates", text)
		if problems is not None and ws is not None and ws.questtime is None:
			problems.add("dates", "the project names no quest date file: set \"questtime\" in the project file (the mod's db/CustomQuests/QuestTimeData.json)")
		dates = {k: dates.get(k) for k in TIME_KEYS} if isinstance(dates, dict) else None
	return only, dates


# --- the files -------------------------------------------------------------------------------------------------

def side_of(ws, quest_id):
	""""usec" or "bear" when the project's side file keeps the quest to that faction, else None."""
	data = ws.questside.data if ws.questside is not None else None
	if not isinstance(data, dict):
		return None
	for side, key in SIDES.items():
		if quest_id in (data.get(key) or []):
			return side
	return None


def dates_of(ws, quest_id):
	data = ws.questtime.data if ws.questtime is not None else None
	return data.get(quest_id) if isinstance(data, dict) else None


def describe(ws, quest_id):
	"""The spec keys of a quest's side and dates, for `quest show`."""
	found = {}
	side = side_of(ws, quest_id)
	if side:
		found["onlyFor"] = side
	dates = dates_of(ws, quest_id)
	if dates is not None:
		found["dates"] = dates
	return found


def apply(ws, quest_id, only, dates, replace=False):
	"""Put a quest's side and dates in the project's files. replace: the spec is the whole quest (`quest update`), so
	what it doesn't give is taken out; otherwise only what it gives is set."""
	if ws.questside is not None and (only is not None or replace) and isinstance(ws.questside.data, dict):
		def set_side(data):
			for side, key in SIDES.items():
				listed = [q for q in data.get(key) or [] if q != quest_id]
				if side == only:
					listed.append(quest_id)
				data[key] = listed
		ws.questside.change("Quest side", set_side)
	if ws.questtime is not None and (dates is not None or replace) and isinstance(ws.questtime.data, dict):
		def set_dates(data):
			if dates is None:
				data.pop(quest_id, None)
			else:
				data[quest_id] = dates
		ws.questtime.change("Quest dates", set_dates)


def forget(ws, quest_id):
	"""Take a removed quest out of the side and date files; returns what was taken out."""
	gone = describe(ws, quest_id)
	apply(ws, quest_id, None, None, replace=True)
	return gone


# --- checks ----------------------------------------------------------------------------------------------------

def _known(ws, quest_id):
	return quest_id in ws.quests.data or ws.gamedata.knows_quest(quest_id)


def problems(ws):
	"""Every problem of the project's side and date files, shaped as `check` gives them: {level, file, path, message},
	and "quest" (its id) for a problem with one quest's entry."""
	found = []

	def add(level, file, path, text, quest=None):
		found.append({"level": level, "file": file, "path": list(path), "message": text, **({"quest": quest} if quest else {})})

	if ws.questside is not None:
		name, data = ws.path("questside").name, ws.questside.data
		if not isinstance(data, dict):
			add(ERROR, name, [], "must be an object: {\"usecOnlyQuests\": [...], \"bearOnlyQuests\": [...]}")
		else:
			for key in SIDES.values():
				if key not in data:
					add(ERROR, name, [key], f"is missing: WTT-CommonLib reads the file only with both usecOnlyQuests and bearOnlyQuests")
				elif not isinstance(data[key], list):
					add(ERROR, name, [key], "must be a list of quest ids")
			for key in set(data) - set(SIDES.values()):
				add(WARNING, name, [key], "isn't read (the keys are usecOnlyQuests and bearOnlyQuests)")
			usec = [q for q in data.get("usecOnlyQuests") or [] if isinstance(data.get("usecOnlyQuests"), list)]
			bear = [q for q in data.get("bearOnlyQuests") or [] if isinstance(data.get("bearOnlyQuests"), list)]
			for key, ids in (("usecOnlyQuests", usec), ("bearOnlyQuests", bear)):
				for i, quest_id in enumerate(ids):
					if not is_id(quest_id):
						add(WARNING, name, [key, i], f"{quest_id!r} isn't a valid id: WTT-CommonLib skips it", str(quest_id))
					elif not _known(ws, quest_id):
						add(WARNING, name, [key, i], f"No quest {quest_id} is known (the project's, the base game's or a reference file's)", quest_id)
					elif key == "usecOnlyQuests" and quest_id in bear:
						add(ERROR, name, [key, i], f"{quest_id} is in both lists, so neither faction gets it", quest_id)
			for key, ids in (("usecOnlyQuests", usec), ("bearOnlyQuests", bear)):
				only = "usec" if key == "usecOnlyQuests" else "bear"
				for i, quest_id in enumerate(ids):
					quest = ws.quests.data.get(quest_id) if isinstance(quest_id, str) else None
					side = str((quest or {}).get("side", "")).lower()
					if isinstance(quest, dict) and side in SIDES and side != only:
						add(WARNING, name, [key, i], f"{quest_label(quest, quest_id)} is only for {only.upper()}s here, but its side is {quest['side']}", quest_id)
	if ws.questtime is not None:
		name, data = ws.path("questtime").name, ws.questtime.data
		if not isinstance(data, dict):
			add(ERROR, name, [], "must be an object: {quest id: {\"StartMonth\", \"StartDay\", \"EndMonth\", \"EndDay\"}}")
		else:
			for quest_id, window in data.items():
				for level, text in window_problems(window):
					add(level, name, [quest_id], text, quest_id)
				if not _known(ws, quest_id):
					add(WARNING, name, [quest_id], f"No quest {quest_id} is known (the project's, the base game's or a reference file's)", quest_id)
	return found


# --- images ----------------------------------------------------------------------------------------------------

def image_folders(ws):
	"""The folders the project names for quest images ("images": a folder or a list of them)."""
	value = ws.config.get("images")
	values = value if isinstance(value, list) else [value] if value else []
	return [ws._full(v) for v in values if isinstance(v, str)]


def image_name(quest):
	"""The name a quest's image is served by (its file name less the extension), or ""."""
	image = quest.get("image")
	if not isinstance(image, str) or not image:
		return ""
	return PurePosixPath(image).stem


def base_game_images(ws):
	if getattr(ws, "_base_images", None) is None:
		ws._base_images = {image_name(q) for q in ws.gamedata.vanilla_quests.values() if isinstance(q, dict)}
	return ws._base_images


def image_file(ws, name):
	"""The image file with this name (any of the types WTT serves) in the project's image folders, or None."""
	for folder in image_folders(ws):
		for kind in IMAGE_TYPES:
			for path in (folder / f"{name}{kind}", folder / f"{name}{kind.upper()}"):
				if path.is_file():
					return path
	return None


def image_problems(ws):
	"""Warnings for quests whose image the server won't have: not the base game's, and not in the image folders."""
	found = []
	folders = image_folders(ws)
	for quest_id, quest in ws.quests.data.items():
		if not isinstance(quest, dict):
			continue
		image = quest.get("image")
		name = image_name(quest)
		if not name:
			continue
		if not str(image).startswith(ICON_ROUTE):
			found.append({"level": WARNING, "file": "quests", "path": [quest_id, "image"], "where": quest_label(quest, quest_id), "message": f"An image is served at {ICON_ROUTE}<name>.png (WTT-CommonLib's quest images too), not {image}."})
		elif name not in base_game_images(ws) and image_file(ws, name) is None:
			where = f"the image folders ({', '.join(str(f) for f in folders)})" if folders else "an image folder (the project names none: set \"images\")"
			found.append({"level": WARNING, "file": "quests", "path": [quest_id, "image"], "where": quest_label(quest, quest_id), "message": f"The image {name} isn't the base game's, nor in {where}: the quest would show no icon."})
	return found


def package(ws, out_dir, by_trader):
	"""({path: data, or a Path to copy}, notes) of the side and date files and the quests' images."""
	files, notes = {}, []
	base = Path(out_dir) / "db" / "CustomQuests"
	side = ws.questside.data if ws.questside is not None else None
	if isinstance(side, dict) and any(side.get(k) for k in SIDES.values()):
		files[base / SIDE_FILE] = {**empty_side(), **side}
	dates = ws.questtime.data if ws.questtime is not None else None
	if isinstance(dates, dict) and dates:
		files[base / TIME_FILE] = dates
	for trader, quests in by_trader.items():
		for quest in quests.values():
			name = image_name(quest)
			if not name or name in base_game_images(ws):
				continue
			found = image_file(ws, name)
			if found is None:
				notes.append(f"{quest_label(quest, quest.get('_id'))}'s image {name} isn't in the project's image folders: it isn't packaged.")
			else:
				files[base / trader / "Images" / found.name] = found
	return files, notes


def write(files):
	"""Copy the files package gives as paths (images)."""
	for target, source in files.items():
		target.parent.mkdir(parents=True, exist_ok=True)
		shutil.copyfile(source, target)
