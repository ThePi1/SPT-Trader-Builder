"""Item spawns for the command line (`python -m cli spawns ...`, and `check`): the project's item spawn file (WTT-CommonLib's
CustomLootspawns, maps.spawns), checked as the Zones tab checks them (ui/zones_tab.ZonesTab._check_spawn): against the
other spawns known (the file's and the references'), the map's floor (when imported), what is known of the items (the
game's, the references' and WTT custom items) and the base game's loot (when an SPT install has it). No Qt.
"""

from maps import spawns as S
from schema.issues import ERROR


class SpawnError(Exception):
	pass


def forced(ws):
	"""True if the project's spawn file holds forced spawns (its folder says, else its name; a new file's are, as the
	Zones tab has it)."""
	return S.file_forced(ws.path("spawns")) is not False


def file_name(ws):
	path = ws.path("spawns")
	return path.name if path is not None else "spawns"


def mine(ws):
	"""([Spawn], {(map name, index): why it can't be read}) of the project's spawn file ([] without one)."""
	if ws.spawns is None:
		return [], {}
	return S.read_spawns(ws.spawns.data, file_name(ws), forced(ws))


def others(ws):
	"""The spawns of the reference files' spawn files."""
	found = []
	for data, name, is_forced in ws.references.spawn_files():
		found += S.read_spawns(data, name, is_forced)[0]
	return found


def facts(ws):
	if getattr(ws, "_item_facts", None) is None:
		ws._item_facts = S.ItemFacts(ws.gamedata, ws.references.custom_items())
	return ws._item_facts


def check(ws, spawn, everyone, notes=None):
	"""(errors, warnings, notes) of one spawn, as the Zones tab gives them. everyone: every spawn known (yours and the
	references'). notes, a list, is told when the loot can't be read."""
	index = ws.zone_index()
	floors = index.map(spawn.location).floors if spawn.location in index.game_maps else None
	try:
		loot = ws.loot(spawn.location)
	except ValueError as e:
		loot = None
		if notes is not None and str(e) not in notes:
			notes.append(str(e))
	return S.check_spawn(spawn, everyone, floors, facts(ws), loot)


def where(spawn):
	return f"spawn {spawn.id or '(no Id)'} ({spawn.map_name} #{spawn.index})"


def problems(ws, notes=None):
	"""Every problem of the project's spawn file, shaped as `check` gives zone problems: {level, file, where, message}
	(or `path` [map name, index] for an entry that can't be read)."""
	if ws.spawns is None:
		return []
	found_spawns, broken = mine(ws)
	everyone = others(ws) + found_spawns
	name = file_name(ws)
	found = [{"level": ERROR, "file": name, "path": [m, i], "message": why} for (m, i), why in broken.items()]
	if not isinstance(ws.spawns.data, dict):
		found.append({"level": ERROR, "file": name, "path": [], "message": "An item spawn file must be an object: {map name: [spawns]}."})
	for spawn in found_spawns:
		errors, warnings, _notes = check(ws, spawn, everyone, notes)
		for level, texts in ((ERROR, errors), ("warning", warnings)):
			for text in texts:
				found.append({"level": level, "file": name, "where": where(spawn), "message": text})
	return found


def describe(spawn, ws):
	"""A spawn as the commands list it."""
	entry = {
		"id": spawn.id, "map": spawn.map_name, "index": spawn.index, "location": spawn.location,
		"item": spawn.item, "item_name": facts(ws).name(spawn.item) if spawn.item else "", "count": spawn.count,
		"position": [round(v, 3) for v in spawn.position], "yaw": round(spawn.yaw, 2),
		"spawns": spawn.chance_text(), "probability": spawn.probability, "always": spawn.always, "forced": spawn.forced,
		"gravity": spawn.gravity, "random_rotation": spawn.random_rotation, "locationId": spawn.location_id,
	}
	if spawn.source and spawn.source != file_name(ws):
		entry["file"] = spawn.source
	return entry


def find(ws, text):
	"""The spawn of the project's file named by text: its template Id, or <map name>:<index>."""
	spawns, _broken = mine(ws)
	exact = [s for s in spawns if s.id == text]
	if len(exact) == 1:
		return exact[0]
	if len(exact) > 1:
		raise SpawnError(f"{len(exact)} spawns have the Id '{text}' (alternatives): name one as <map>:<index> ({', '.join(f'{s.map_name}:{s.index}' for s in exact)}).")
	if ":" in text:
		map_name, _colon, number = text.rpartition(":")
		for s in spawns:
			if s.map_name == map_name and str(s.index) == number:
				return s
	partial = [s for s in spawns if text.lower() in s.id.lower()]
	if len(partial) == 1:
		return partial[0]
	if partial:
		raise SpawnError(f"{len(partial)} spawns have '{text}' in their Id: {', '.join(f'{s.id} ({s.map_name}:{s.index})' for s in partial[:10])}.")
	raise SpawnError(f"The spawn file has no spawn '{text}' (give its Id, or <map>:<index> from `spawns list`).")


def place(ws, location, x, z, y=None, exact=False, gravity=True):
	"""(the height for a new spawn at x, z, notes): on the floor (or the top of what is there) nearest y, else the
	lowest, LIFT above it when it falls onto it; exact keeps y as given."""
	notes = []
	if exact:
		if y is None:
			raise SpawnError("--exact needs the height: --at x,z,y.")
		return y, notes
	index = ws.zone_index()
	if location not in index.game_maps:
		if y is None:
			raise SpawnError(f"{location} isn't imported, so there is no floor to put it on: give the height (--at x,z,y --exact), or run `maps import`.")
		notes.append(f"{location} isn't imported: the spawn is at the height given.")
		return y, notes
	floors = index.map(location).floors
	heights = floors.floors_at(x, z)
	if not heights:
		if y is None:
			raise SpawnError(f"No floor is mapped at {x}, {z}: give the height (--at x,z,y --exact).")
		notes.append("No floor is mapped here: the spawn is at the height given.")
		return y, notes
	floor = min(heights, key=lambda h: abs(h - y)) if y is not None else min(heights)
	if len(heights) > 1:
		notes.append(f"Floors here: {', '.join(f'{h:.2f}' for h in sorted(heights))}; on {floor:.2f}" + (" (the lowest: give x,z,y for another)." if y is None else "."))
	return floor + (S.LIFT if gravity else 0.0), notes
