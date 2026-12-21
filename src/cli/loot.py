"""The base game's loot for the command line (`python -m cli loot ...`): read only, as the Zones tab's Loot page shows it
(ui/loot_page.py): a map's loot, where an item spawns with its real chance in a raid, and what a spot or container can
hold. The loot comes from an SPT install (Workspace.loot) with Settings > Loot's multipliers. No Qt.
"""

import numpy as np

from maps import loot as L

KIND_WORD = {L.LOOSE: "loose", L.CONTAINER: "container", L.PLACED: "quest_item"}


class LootError(Exception):
	pass


def of(ws, location):
	"""The map's maps.loot.Loot, or LootError saying why there is none."""
	index = ws.zone_index()
	if location not in index.game_maps:
		raise LootError(f"{location} hasn't been imported: run `maps import` first (the loot's places come from the map).")
	try:
		loot = ws.loot(location)
	except ValueError as e:
		raise LootError(str(e)) from e
	if loot is None:
		looked = ", ".join(str(d) for d in ws.loot_databases()) or "none"
		raise LootError(
			f"No SPT install with the loot of {location} is known (looked in: {looked}): set \"game\" or \"database\" in the "
			"project file to an SPT 4.1 install, or the database folder in the app's settings."
		)
	return loot


def area(ws, loot, spot):
	"""The part of the map a spot is in (the smallest of the map's areas around it), or "" (as the Loot page says it)."""
	x, _y, z = (float(v) for v in loot.at[spot])
	around = [
		((a["max"][0] - a["min"][0]) * (a["max"][2] - a["min"][2]), a["name"]) for a in ws.zone_index().map(loot.location).areas
		if a["min"][0] <= x <= a["max"][0] and a["min"][2] <= z <= a["max"][2]
	]
	return min(around)[1].removesuffix("_indoor").removesuffix("_Indoor").replace("_", " ") if around else ""


def multipliers(loot):
	"""The loot multipliers used, and which came from Settings > Loot."""
	found = {"loose": loot.loose_multiplier, "containers": loot.container_multiplier}
	if loot.overrides:
		found["from_settings"] = sorted(loot.overrides)
	return found


def summary(ws, loot):
	return {
		"map": loot.location, "loose_spots": loot.loose, "loose_per_raid": round(loot.used, 1),
		"containers": int((loot.kind == L.CONTAINER).sum()), "quest_item_spots": loot.placed, "items": len(loot.tpls),
		"multipliers": multipliers(loot), "containers_placed": loot.has_places,
	}


def _chance(value):
	return {"chance": L.percent(value), "p": round(float(value), 6)}


def spot_row(ws, names, loot, spot, chance=None):
	"""A spot as the commands list it: what it is, where, its chance in a raid (of anything being there, or of `chance`)."""
	kind = int(loot.kind[spot])
	row = {"spot": int(spot), "kind": KIND_WORD[kind], "id": loot.location_id(spot), "at": [round(float(v), 2) for v in loot.at[spot]]}
	if kind == L.CONTAINER:
		tpl = loot.container_type(spot)
		row["container"] = names(tpl)
		row["container_tpl"] = tpl
	where = area(ws, loot, spot)
	if where:
		row["area"] = where
	row.update(_chance(loot.chance[spot] if chance is None else chance))
	if loot.alternatives(spot) > 1:
		row["alternatives"] = loot.alternatives(spot)
	return row


def item_on(ws, names, loot, tpl, limit, kinds=None):
	"""Where an item spawns on a map: its spots by chance, how many a raid has on average and the server's limit."""
	chances = loot.chances(tpl)
	spots = np.flatnonzero(chances > 0)
	if kinds:
		spots = spots[np.isin(loot.kind[spots], [k for k, w in KIND_WORD.items() if w in kinds])]
	order = spots[np.argsort(-chances[spots], kind="stable")]
	by_kind = {KIND_WORD[k]: int((loot.kind[spots] == k).sum()) for k in KIND_WORD if (loot.kind[spots] == k).any()}
	result = {
		"map": loot.location, "spots": len(spots), "by_kind": by_kind,
		"per_raid": round(loot.expected(tpl, chances), 3),
	}
	most = loot.limit(tpl)
	if most is not None:
		result["limit"] = most
	result["top"] = [spot_row(ws, names, loot, int(s), chances[s]) for s in order[:limit]]
	return result


def nearest(loot, x, z, y=None, radius=3.0, kinds=None):
	"""The spots within radius (metres, across) of x, z (and nearest y when given), the nearest first."""
	at = loot.at.astype(float)
	gap = np.hypot(at[:, 0] - x, at[:, 2] - z)
	if y is not None:
		gap = np.hypot(gap, at[:, 1] - y)
	ok = gap <= radius
	if kinds:
		ok &= np.isin(loot.kind, [k for k, w in KIND_WORD.items() if w in kinds])
	found = np.flatnonzero(ok)
	return [(int(s), float(gap[s])) for s in found[np.argsort(gap[found], kind="stable")]]


def by_id(loot, text):
	"""The spot whose locationId or container id is text, or None."""
	for spot in range(len(loot)):
		if loot.location_id(spot) == text:
			return spot
	return None


def what_it_holds(ws, names, loot, spot, limit):
	"""A spot with every item it can have: the chance when there is loot there, and in a raid."""
	row = spot_row(ws, names, loot, spot)
	holds = loot.holds(spot)
	if holds is not None:
		row["items_on_average"] = round(holds, 2)
	places = loot.places(spot)
	if len(places) > 1:
		row["places"] = [[round(v, 2) for v in p] for p in places]
	items = loot.items(spot)
	row["pool"] = len(items)
	row["items"] = [
		{"item": names(tpl), "tpl": tpl, "when_there": L.percent(there), "in_a_raid": L.percent(raid), "p": round(raid, 6)}
		for tpl, there, raid in items[:limit]
	]
	return row
