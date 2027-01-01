"""The base game's loot on a map: where it spawns, what can spawn there, and how likely that is in a raid.

It comes from an SPT install's own files (SPT_Data): the program's bundled game data has none of it.
- database/locations/<map>/looseLoot.json: the loose loot spots ("spawnpoints", each with a list of items it can have)
  and the ones that are always there ("spawnpointsForced": the quest items).
- .../staticContainers.json, staticLoot.json, statics.json: the containers, what each type of container holds, and the
  groups containers are picked from. They give no positions (all are 0, 0, 0): the game finds a container by its id in
  its scenes, so the map import does too (maps.mapdata.scene_containers).
- configs/location.json, item.json, seasonalevents.json: how much loot, what is never loot, what is only for an event.

Those files are big (Lighthouse's loose loot is 126 MB and takes 850 MB of memory to read), so what is needed of a map
is kept beside the imported maps (<location>.loot.npz, a few MB), and made again when the files change.

How likely things are follows the server's code (LocationLootGenerator), outside the seasonal events. As in SPT 4.1.6
(5.0 differs in a few points: see rules):
- Loose loot: the server uses N = multiplier x (a normally distributed number, spawnpointCount) spots a raid. The ones
  with probability 1 come first; the rest are drawn one by one by their probability, without putting any back. So a
  spot's chance isn't its probability but about 1 - exp(-k x probability), with k such that the chances add up to N
  (chances: within about half a point of simulated raids). Then one item is drawn from the spot's own list.
- What is always there (the placed spots, and loose ones with IsAlwaysSpawn): those that share a template id are
  alternatives, one of them a raid by their probability.
- Containers: some are always there. The others are drawn from their group (a number between the group's min and max),
  and those draws do put back, so one can be drawn twice and others are left out. Ones in no group are first let
  through by their probability, then drawn the same way from those that were.
- What is in a container: a number of items drawn by the container type's list. Items that don't fit are dropped, which
  isn't counted here, so big items are a little rarer than said.
- Some items are limited to a few a raid (lootMaxSpawnLimits).
A server with loot mods, or other settings than the files say, differs; a map's two multipliers (looseLootMultiplier and
staticLootMultiplier) can be given apart from the files, as Settings > Loot does. No Qt.
"""

import json
import logging
import re
from pathlib import Path
from statistics import NormalDist

import numpy as np

from core import jsonio, versions

log = logging.getLogger(__name__)

FORMAT = 3  # (3: what the SPT versions differ in)
# (2: a container's item counts are kept as the files have them, and staticLootMultiplier apart)
LOOT_SUFFIX = ".loot.npz"
LOOSE, CONTAINER, PLACED = 0, 1, 2  # the kinds of spot (PLACED: the forced spawns, every one a quest item)
KIND_NAME = {LOOSE: "Loose loot", CONTAINER: "Container", PLACED: "Quest item"}
GRAVITY, RANDOM_TURN, ALWAYS = 1, 2, 4  # a loose spot's flags
QUANTILES = 15  # how many sizes of raid loot the chances are averaged over


def rules():
	"""How the current SPT version's server draws loot, where versions differ (its game.json's "loot"):
	- grouped_containers_put_back: a container drawn from its group can be drawn again (4.1), so fewer come
	- always_spawns_can_miss: a spot that is always there still needs luck: the probabilities of its places added up (5.0)
	- count_includes_forced: what is always there counts toward the number of loose loot spots (5.0)
	- always_draws_item: ... and has one of its items by chance (5.0), not the first of them
	- event_spots: the spots left out outside their event, by their template id (regular expressions)"""
	return versions.current().facts["loot"]


@versions.per_version
def seasonal():
	"""The items that are never loot outside their event (SeasonalEventService.ChristmasEventItems and HalloweenEventItems)."""
	return frozenset(versions.current().facts["seasonal_items"])


def _of_an_event(name):
	return any(re.search(pattern, name, re.IGNORECASE) for pattern in rules()["event_spots"])


def percent(chance):
	"""A chance (0 to 1) as people read it: 43%, 5.4%, 0.12%, 0.054%, under 0.001%; near certain: 99.7%, 99.95%, 99.995%,
	over 99.999%."""
	value = 100.0 * float(chance)
	if 0 < value < 0.001:
		return "under 0.001%"
	rest = 100.0 - value
	if 0 < rest < 0.55:  # (as many decimals as the gap to 100% needs, so it never rounds to 100%)
		return "over 99.999%" if rest < 0.001 else f"{value:.3f}%" if rest < 0.0095 else f"{value:.2f}%" if rest < 0.095 else f"{value:.1f}%"
	return f"{value:.0f}%" if value >= 9.95 or value == 0 else f"{value:.1f}%" if value >= 0.95 else f"{value:.2f}%" if value >= 0.095 else f"{value:.3f}%"


# --- how likely ------------------------------------------------------------------------------------------

def _solve(weights, wanted):
	"""For each number of spots wanted, the k with sum(1 - exp(-k w)) = wanted (see the module's text)."""
	wanted = np.clip(np.asarray(wanted, dtype=float), 0.0, max(len(weights) * 0.9995, 0.0))
	total = weights.sum()
	if not len(weights) or total <= 0:
		return np.zeros(len(wanted))
	k = wanted / total  # (never above the answer, and the sum bends down, so Newton's steps only climb toward it)
	for _ in range(60):
		left = np.exp(-k[:, None] * weights[None, :])
		step = (wanted - (1.0 - left).sum(axis=1)) / np.maximum((left * weights).sum(axis=1), 1e-12)
		k += np.maximum(step, 0.0)
		if np.all(step <= 1e-6 * np.maximum(k, 1e-9)):
			break
	return k


def draw_rates(weights, always, mean, std, multiplier):
	"""The k of each size of raid loot (QUANTILES equally likely ones): a spot's chance is the mean of 1 - exp(-k w).
	weights: the probabilities of the spots drawn from; always: how many come before them (probability 1)."""
	if std > 0:
		normal = NormalDist(mean, std)
		low = normal.cdf(0.0)  # (the server draws again for a number below 0)
		sizes = np.array([normal.inv_cdf(low + (1.0 - low) * (i + 0.5) / QUANTILES) for i in range(QUANTILES)])
	else:
		sizes = np.array([mean])
	return _solve(np.asarray(weights, dtype=float), np.round(multiplier * sizes) - always)


def chance_at(rates, weights):
	"""The chance in a raid of spots with these probabilities, for the rates of draw_rates."""
	return (1.0 - np.exp(-np.outer(rates, np.asarray(weights, dtype=float)))).mean(axis=0)


def _drawn_once(weights, count):
	"""The chance of each to be among `count` drawn by weight without putting back (exact for one, else as _solve has it)."""
	if count >= len(weights):
		return np.ones(len(weights))
	if count <= 1:
		return weights * count
	return 1.0 - np.exp(-_solve(weights, [count])[0] * weights)


def _percent_roll(p):
	"""RandomUtil.GetChance100(p * 100): a whole number from 1 to 99 no higher than the percentage."""
	return np.clip(np.floor(np.asarray(p, dtype=float) * 100.0 + 1e-9), 0, 99) / 99.0


def container_chances(probability, always, group, group_min, group_max, put_back=True):
	"""The chance in a raid of each container. group: the index of its group, -1 for none. put_back: see rules."""
	chance = np.where(always, 1.0, 0.0)
	drawn = ~always
	for g in range(len(group_min)):
		mine = np.flatnonzero(drawn & (group == g))
		if not len(mine):
			continue
		w = probability[mine] / max(probability[mine].sum(), 1e-12)
		low, high = int(group_min[g]), max(int(group_max[g]), int(group_min[g]))
		counts = range(low, high + 1)
		if put_back:
			each = [np.ones(len(mine)) if c > len(mine) else 1.0 - (1.0 - w) ** c for c in counts]
		else:
			each = [_drawn_once(w, c) for c in counts]
		chance[mine] = np.mean(each, axis=0)
	free = np.flatnonzero(drawn & (group < 0))
	if len(free):
		p = probability[free]
		through = _percent_roll(p)
		if not put_back:  # (all that were let through are drawn)
			chance[free] = through
			return chance
		others, weight = through.sum() - through, (through * p).sum() - through * p
		# (drawn as many times as were let through, from those: with nothing else let through it is drawn for sure)
		chance[free] = through * (1.0 - (1.0 - p / np.maximum(weight + p, 1e-12)) ** (others + 1.0))
	return chance


# --- reading SPT's files -----------------------------------------------------------------------------------

def loot_database(candidates, location):
	"""The first of these SPT_Data/database folders that has the loot of a map, or None. One of another SPT version isn't
	taken."""
	for folder in candidates:
		if folder and versions.detect(folder) in (None, versions.current()) and (Path(folder) / "locations" / location.lower() / "looseLoot.json").is_file():
			return Path(folder)
	return None


def _sources(database, location):
	folder, configs = Path(database) / "locations" / location.lower(), Path(database).parent / "configs"
	return {
		"loose": folder / "looseLoot.json", "containers": folder / "staticContainers.json", "contents": folder / "staticLoot.json",
		"groups": folder / "statics.json", "location": configs / "location.json", "items": configs / "item.json",
		"events": configs / "seasonalevents.json",
	}


def default_multipliers(database):
	"""{map key (lower case): (looseLootMultiplier, staticLootMultiplier)} of an SPT_Data/database folder's configs/location.json
	({} when it has none)."""
	config = _read(Path(database).parent / "configs" / "location.json", {}) if database else {}
	loose, more = config.get("looseLootMultiplier") or {}, config.get("staticLootMultiplier") or {}
	if not isinstance(loose, dict) or not isinstance(more, dict):
		return {}
	number = lambda value, default: float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default
	return {str(key).lower(): (number(loose.get(key), loose.get("default", 1.0)), number(more.get(key), 1.0)) for key in {*loose, *more} if key != "default"}


def stamp(database, location):
	"""What tells whether the loot kept for a map is of these files as they are now."""
	found = {"format": FORMAT, "database": str(Path(database).resolve())}
	for name, path in _sources(database, location).items():
		try:
			info = path.stat()
			found[name] = [info.st_size, info.st_mtime_ns]
		except OSError:
			found[name] = None
	return json.dumps(found, sort_keys=True)


def _read(path, default):
	try:
		data = json.loads(path.read_bytes())
	except (OSError, ValueError) as e:
		log.warning(f"Couldn't read {path}: {e}")
		return default
	return data if isinstance(data, type(default)) else default


def _vec(part):
	return [float((part or {}).get(a) or 0.0) for a in "xyz"]


class _Lists:
	"""Item lists one after another: each a run of (item, its share of the list)."""

	def __init__(self, known):
		self.known, self.item, self.share, self.ends = known, [], [], [0]

	def add(self, weights):
		total = sum(weights.values())
		for tpl, weight in sorted(weights.items(), key=lambda kv: -kv[1]):
			if weight > 0:
				self.item.append(self.known.setdefault(tpl, len(self.known)))
				self.share.append(weight / total)
		self.ends.append(len(self.item))

	def arrays(self, name):
		return {
			f"{name}_item": np.asarray(self.item, np.int32), f"{name}_share": np.asarray(self.share, np.float32),
			f"{name}_ends": np.asarray(self.ends, np.int64),
		}


def read_files(database, location):
	"""The loot of a map from SPT's files, as the arrays Loot works with (and <location>.loot.npz holds)."""
	files = _sources(database, location)
	key = location.lower()
	config, events = _read(files["location"], {}), _read(files["events"], {})
	never = seasonal() | set(_read(files["items"], {}).get("lootableItemBlacklist") or ())
	left_out = set((config.get("looseLootBlacklist") or {}).get(key) or ())
	multipliers = config.get("looseLootMultiplier") or {}
	known, arrays = {}, {}

	loose = _read(files["loose"], {})
	count = loose.get("spawnpointCount") or {}
	ids, names, at, turn, probability, flags, lists = [], [], [], [], [], [], _Lists(known)
	place_spot, place_at, place_weight = [], [], []
	for point in loose.get("spawnpoints") or ():
		template = point.get("template") or {}
		name = str(template.get("Id") or "")
		if _of_an_event(name) or name in left_out:
			continue
		tpl_of = {i.get("composedKey"): i.get("_tpl") for i in template.get("Items") or () if i.get("composedKey")}
		weights = {}
		for entry in point.get("itemDistribution") or ():
			tpl = tpl_of.get((entry.get("composedKey") or {}).get("key"))
			if tpl and tpl not in never:
				weights[tpl] = weights.get(tpl, 0.0) + float(entry.get("relativeProbability") or 0.0)
		always = template.get("IsAlwaysSpawn") is True
		if always and template.get("Items") and not (rules()["always_draws_item"] and weights):  # (then the first item is the one, as for a forced spawn)
			weights = {template["Items"][0].get("_tpl"): 1.0}
		places = template.get("GroupPositions") or () if template.get("IsGroupPosition") else ()
		for place in places:
			place_spot.append(len(ids))
			place_at.append(_vec(place.get("Position")))
			place_weight.append(float(place.get("Weight") or 0.0))
		ids.append(str(point.get("locationId") or ""))
		names.append(name if always else "")
		at.append(_vec(template.get("Position")))
		turn.append(_vec(template.get("Rotation")))
		probability.append(float(point.get("probability") or 0.0) if point.get("probability") is not None or not always else 1.0)
		flags.append((GRAVITY if template.get("useGravity") else 0) | (RANDOM_TURN if template.get("randomRotation") else 0) | (ALWAYS if always else 0))
		lists.add(weights)
	arrays.update(
		loose_id=np.asarray(ids, str), loose_name=np.asarray(names, str), loose_at=np.asarray(at, np.float32).reshape(-1, 3), loose_turn=np.asarray(turn, np.float32).reshape(-1, 3),
		loose_probability=np.asarray(probability, float), loose_flags=np.asarray(flags, np.uint8), **lists.arrays("loose"),
		place_spot=np.asarray(place_spot, np.int32), place_at=np.asarray(place_at, np.float32).reshape(-1, 3), place_weight=np.asarray(place_weight, float),
		size=np.array([float(count.get("mean") or 0.0), float(count.get("std") or 0.0), float(multipliers.get(key, multipliers.get("default", 1.0)))]),
	)

	ids, names, at, turn, probability, items = [], [], [], [], [], []
	for point in loose.get("spawnpointsForced") or ():
		template = point.get("template") or {}
		first = next(iter(template.get("Items") or ()), None)
		if _of_an_event(str(template.get("Id") or "")) or not first or first.get("_tpl") in seasonal():
			continue
		ids.append(str(point.get("locationId") or ""))
		names.append(str(template.get("Id") or ""))
		at.append(_vec(template.get("Position")))
		turn.append(_vec(template.get("Rotation")))
		probability.append(float(point["probability"]) if point.get("probability") is not None else 1.0)
		items.append(known.setdefault(first["_tpl"], len(known)))
	del loose
	arrays.update(
		placed_id=np.asarray(ids, str), placed_name=np.asarray(names, str), placed_at=np.asarray(at, np.float32).reshape(-1, 3),
		placed_turn=np.asarray(turn, np.float32).reshape(-1, 3), placed_probability=np.asarray(probability, float), placed_item=np.asarray(items, np.int32),
	)

	static, contents, statics = _read(files["containers"], {}), _read(files["contents"], {}), _read(files["groups"], {})
	settings = config.get("containerRandomisationSettings") or {}
	drawn = bool(settings.get("enabled")) and key in (settings.get("maps") or {})
	fixed_types = set(settings.get("containerTypesToNotRandomise") or ())
	only_christmas = set(events.get("christmasContainerIds") or ())
	groups, types = {}, {}
	for name, limits in (statics.get("containersGroups") or {}).items():
		groups[name] = (
			round((limits.get("minContainers") or 0) * (settings.get("containerGroupMinSizeMultiplier") or 1)),
			round((limits.get("maxContainers") or 0) * (settings.get("containerGroupMaxSizeMultiplier") or 1)),
		)
	group_of = {name: i for i, name in enumerate(groups)}
	ids, kinds, probability, always, group = [], [], [], [], []
	for container in static.get("staticContainers") or ():
		template = container.get("template") or {}
		name, first = str(template.get("Id") or ""), next(iter(template.get("Items") or ()), None)
		if not first or name in only_christmas:
			continue
		p, tpl = float(container.get("probability") or 0.0), first.get("_tpl")
		sure = p == 1.0 or template.get("IsAlwaysSpawn") is True or tpl in fixed_types or not drawn
		where = (statics.get("containers") or {}).get(name)
		if where is None and not sure:  # (the server logs an error and leaves it out)
			continue
		ids.append(name)
		kinds.append(types.setdefault(tpl, len(types)))
		probability.append(p)
		always.append(sure)
		group.append(group_of.get((where or {}).get("groupId") or "", -1))
	arrays.update(
		container_id=np.asarray(ids, str), container_type=np.asarray(kinds, np.int32), container_probability=np.asarray(probability, float),
		container_always=np.asarray(always, bool), container_group=np.asarray(group, np.int32),
		group_limits=np.asarray(list(groups.values()), np.int32).reshape(-1, 2),
	)
	lists, counts, count_ends = _Lists(known), [], [0]
	more = float((config.get("staticLootMultiplier") or {}).get(key, 1.0))
	for tpl in types:
		entry = contents.get(tpl) or {}
		weights = {}
		for item in entry.get("itemDistribution") or ():
			if item.get("tpl") and item["tpl"] not in never:
				weights[item["tpl"]] = weights.get(item["tpl"], 0.0) + float(item.get("relativeProbability") or 0.0)
		lists.add(weights)
		sizes = [(float(c.get("count") or 0), float(c.get("relativeProbability") or 0.0)) for c in entry.get("itemcountDistribution") or ()]
		total = sum(w for _c, w in sizes) or 1.0
		counts += [(c, w / total) for c, w in sizes]
		count_ends.append(len(counts))
	index = {name: i for i, name in enumerate(ids)}
	forced = [
		(index[f["containerId"]], known.setdefault(f["itemTpl"], len(known)))
		for f in static.get("staticForced") or () if f.get("containerId") in index and f.get("itemTpl")
	]
	limits = [(known[tpl], int(most)) for tpl, most in ((config.get("lootMaxSpawnLimits") or {}).get(key) or {}).items() if tpl in known]
	arrays.update(
		type_tpl=np.asarray(list(types), str), **lists.arrays("type"), type_counts=np.asarray(counts, float).reshape(-1, 2),
		type_count_ends=np.asarray(count_ends, np.int64), in_container=np.asarray(forced, np.int32).reshape(-1, 2),
		limits=np.asarray(limits, np.int32).reshape(-1, 2), tpls=np.asarray(list(known), str), static_multiplier=np.array([more]),
	)
	return arrays


def path_of(mapdata):
	"""Where a map's loot is kept (beside the imported map), or None."""
	return mapdata.path.with_name(f"{mapdata.location}{LOOT_SUFFIX}") if mapdata.path else None


def load(mapdata, database, progress=None, loose_multiplier=None, container_multiplier=None):
	"""The loot of an imported map (maps.mapdata.MapData) from an SPT_Data/database folder: the one kept, when it is of
	those files as they are now, else read from them and kept. progress(text, fraction) is told when they are read. The
	multipliers, when given, are used instead of the files' (see Loot)."""
	given = {"loose_multiplier": loose_multiplier, "container_multiplier": container_multiplier}
	say = progress or (lambda text, fraction: None)
	path, now = path_of(mapdata), stamp(database, mapdata.location)
	if path is not None and path.is_file():
		try:
			with np.load(path) as data:
				if str(data["stamp"]) == now:
					return Loot(mapdata.location, {name: data[name] for name in data.files if name != "stamp"}, mapdata.containers, **given)
		except (OSError, ValueError, KeyError) as e:
			log.warning(f"Couldn't read {path}, so it is made again: {e}")
	say("Reading base game loot", 0.1)
	arrays = read_files(database, mapdata.location)
	say("Calculating loot probability", 0.8)
	loot = Loot(mapdata.location, arrays, mapdata.containers, **given)
	if path is not None:
		say("Storing calculated data", 0.9)
		try:
			with jsonio.replacing(path) as f:
				np.savez_compressed(f, stamp=np.asarray(now), **arrays)
		except OSError as e:  # (it is only read again next time)
			log.warning(f"Couldn't write {path}: {e}")
	return loot


# --- one map's loot ------------------------------------------------------------------------------------------

class Loot:
	"""The loot spots of a map, numbered: the loose ones, then the ones always there, then the containers whose place is
	known (containers: {container id: (x, y, z)} from the map import, None when the map was imported without them).

	kind, at and chance (of something being there, in a raid) are arrays with an entry per spot. dots_at and dots_spot
	are the points to draw: a spot each, but one for every place a loose spot can be at (a few have several).

	loose_multiplier and container_multiplier: the map's looseLootMultiplier and staticLootMultiplier when they differ from
	the files' (None: the files'); `overrides` says which were given."""

	def __init__(self, location, arrays, containers=None, loose_multiplier=None, container_multiplier=None):
		self.location = location
		self.a = arrays
		self.rules = rules()
		self.loose_multiplier = float(arrays["size"][2]) if loose_multiplier is None else float(loose_multiplier)
		self.container_multiplier = float(arrays["static_multiplier"][0]) if container_multiplier is None else float(container_multiplier)
		self.overrides = {name: value for name, value in (("loose", loose_multiplier), ("containers", container_multiplier)) if value is not None}
		self.tpls = [str(t) for t in arrays["tpls"]]
		self._number = {tpl: i for i, tpl in enumerate(self.tpls)}
		self.has_places = containers is not None
		containers = containers or {}
		known = [i for i, name in enumerate(arrays["container_id"]) if str(name) in containers]
		self._containers = np.asarray(known, np.int32)
		where = np.asarray([containers[str(arrays["container_id"][i])] for i in known], np.float32).reshape(-1, 3)
		self.loose, self.placed = len(arrays["loose_id"]), len(arrays["placed_id"])
		self.kind = np.repeat([LOOSE, PLACED, CONTAINER], [self.loose, self.placed, len(known)]).astype(np.uint8)
		self.at = np.concatenate([arrays["loose_at"], arrays["placed_at"], where])
		self._always = (arrays["loose_flags"] & ALWAYS) != 0
		self._sure = self._always | (arrays["loose_probability"] == 1.0)
		self._rates = {}
		chance = np.ones(self.loose)
		self._share_out(chance)  # (first: what is always there can count toward the number drawn)
		self._always_there = float(chance[self._always].sum() + self._placed_chance.sum()) if self.rules["count_includes_forced"] else 0.0
		if (~self._sure).any():
			chance[~self._sure] = chance_at(self.rates(), arrays["loose_probability"][~self._sure])
		every = container_chances(
			arrays["container_probability"], arrays["container_always"], arrays["container_group"], *arrays["group_limits"].T,
			put_back=self.rules["grouped_containers_put_back"],
		) if len(arrays["container_id"]) else np.zeros(0)
		self.chance = np.concatenate([chance, self._placed_chance, every[self._containers]])
		self._contents = {}
		self._dots()

	def __len__(self):
		return len(self.kind)

	def _share_out(self, chance):
		"""The chances of what is always there: alternatives (the same template id, loose or placed) share one a raid, by
		their probability. Sets those of the loose spots in `chance`, and _placed_chance; _alike is how many share each."""
		loose = np.flatnonzero(self._always)
		names = np.concatenate([self.a["loose_name"][loose], self.a["placed_name"]]).astype(str)
		p = np.concatenate([self.a["loose_probability"][loose], self.a["placed_probability"]])
		_names, which, sizes = np.unique(names, return_inverse=True, return_counts=True)
		total = np.bincount(which, p, minlength=len(sizes))[which]
		shared = np.where(sizes[which] > 1, p / np.maximum(total, 1e-12), 1.0)
		chance[loose] = shared[:len(loose)]
		if self.rules["always_spawns_can_miss"] and len(loose):  # (there by the chances of its places added up)
			_own, mine = np.unique(self.a["loose_name"][loose].astype(str), return_inverse=True)
			chance[loose] *= np.minimum(np.bincount(mine, self.a["loose_probability"][loose])[mine], 1.0)
		self._placed_chance = shared[len(loose):]
		self._alike = np.ones(self.loose + self.placed, int)
		self._alike[np.concatenate([loose, np.arange(self.loose, self.loose + self.placed)])] = sizes[which]

	def _dots(self):
		spot, at, share = np.arange(len(self)), self.at, np.ones(len(self))
		many = np.unique(self.a["place_spot"])
		if len(many):
			single = ~np.isin(spot, many)
			of, weight = self.a["place_spot"], self.a["place_weight"]
			total = np.bincount(of, weight, minlength=len(self))[of]
			spot = np.concatenate([spot[single], of])
			at = np.concatenate([at[single], self.a["place_at"]])
			share = np.concatenate([share[single], np.where(total > 0, weight / np.where(total > 0, total, 1.0), 0.0)])
		self.dots_spot, self.dots_at, self.dots_share = spot, at.astype(np.float32), share

	# --- loose loot ---------------------------------------------------------------------------------------
	@property
	def used(self):
		"""How many loose loot spots a raid uses, on average."""
		return float(self.chance[:self.loose].sum())

	def rates(self, others=()):
		"""The rates of draw_rates for this map's loose loot, with `others` (the probabilities of spawns a mod adds to it)
		drawn from too."""
		key = tuple(sorted(float(p) for p in others))
		if key not in self._rates:
			mean, std, _files = self.a["size"]
			p = self.a["loose_probability"][~self._sure]
			more = np.array([o for o in key if o < 1.0])
			always = int((self._sure & ~self._always).sum()) + sum(1 for o in key if o >= 1.0) + self._always_there
			if len(self._rates) > 4:
				self._rates.clear()
			self._rates[key] = draw_rates(np.concatenate([p, more]), always, mean, std, self.loose_multiplier)
		return self._rates[key]

	def chance_of(self, probability, others=()):
		"""The chance in a raid of a loose spawn with this probability that a mod adds to the map. others: the
		probabilities of all the spawns added to it, this one's too."""
		if probability >= 1.0:
			return 1.0
		return float(chance_at(self.rates(others or (probability,)), [probability])[0])

	# --- a spot ---------------------------------------------------------------------------------------------
	def _container(self, spot):
		return int(self._containers[spot - self.loose - self.placed])

	def location_id(self, spot):
		"""What the spot is known by: a spawn point's locationId, a container's id."""
		if spot < self.loose:
			return str(self.a["loose_id"][spot])
		if spot < self.loose + self.placed:
			return str(self.a["placed_id"][spot - self.loose])
		return str(self.a["container_id"][self._container(spot)])

	def container_type(self, spot):
		"""The template id of the container there, or None for another kind of spot."""
		if self.kind[spot] != CONTAINER:
			return None
		return str(self.a["type_tpl"][self.a["container_type"][self._container(spot)]])

	def turn(self, spot):
		"""The rotation (Euler angles, degrees) of a loose or placed spot; (0, 0, 0) for a container."""
		if spot < self.loose:
			return tuple(float(v) for v in self.a["loose_turn"][spot])
		return tuple(float(v) for v in self.a["placed_turn"][spot - self.loose]) if spot < self.loose + self.placed else (0.0, 0.0, 0.0)

	def gravity(self, spot):
		return spot < self.loose and bool(self.a["loose_flags"][spot] & GRAVITY)

	def random_turn(self, spot):
		return spot < self.loose and bool(self.a["loose_flags"][spot] & RANDOM_TURN)

	def places(self, spot):
		"""Every place (x, y, z) the spot can be at: several for a few loose ones, whose item is at one of them."""
		return [tuple(float(v) for v in self.dots_at[i]) for i in np.flatnonzero(self.dots_spot == spot)]

	def alternatives(self, spot):
		"""How many places a thing that is always there can be in, one a raid (1: always this one)."""
		return int(self._alike[spot]) if spot < len(self._alike) else 1

	def _counts(self, t):
		"""[(how many items, its odds)] of a type of container: the files' counts times staticLootMultiplier, rounded as the
		server does (to even)."""
		counts = np.array(self.a["type_counts"][self.a["type_count_ends"][t]:self.a["type_count_ends"][t + 1]], float)
		counts[:, 0] = np.round(self.container_multiplier * counts[:, 0])
		return counts

	def _type(self, t):
		"""What a type of container holds: (item numbers, the chance that at least one of each is in it)."""
		if t not in self._contents:
			start, end = self.a["type_ends"][t], self.a["type_ends"][t + 1]
			item, share = self.a["type_item"][start:end], self.a["type_share"][start:end].astype(float)
			counts = self._counts(t)
			some = np.zeros(len(item))
			if len(item) and len(counts):
				rates = _solve(share, counts[:, 0])
				for rate, (count, odds) in zip(rates, counts):
					some += odds * (np.ones(len(item)) if count >= len(item) else 1.0 - np.exp(-rate * share))
			self._contents[t] = (item, some)
		return self._contents[t]

	def holds(self, spot):
		"""How many items a container has in it on average (None for another kind of spot)."""
		if self.kind[spot] != CONTAINER:
			return None
		counts = self._counts(self.a["container_type"][self._container(spot)])
		return float((counts[:, 0] * counts[:, 1]).sum())

	def items(self, spot):
		"""[(item id, its chance when the spot has loot, its chance in a raid)], the likeliest first."""
		if spot < self.loose:
			start, end = self.a["loose_ends"][spot], self.a["loose_ends"][spot + 1]
			item, odds = self.a["loose_item"][start:end], self.a["loose_share"][start:end]
		elif spot < self.loose + self.placed:
			item, odds = self.a["placed_item"][[spot - self.loose]], np.ones(1)
		else:
			c = self._container(spot)
			item, odds = self._type(self.a["container_type"][c])
			sure = self.a["in_container"][self.a["in_container"][:, 0] == c][:, 1]
			if len(sure):
				others = ~np.isin(item, sure)
				item, odds = np.concatenate([sure, item[others]]), np.concatenate([np.ones(len(sure)), odds[others]])
		order = np.argsort(-np.asarray(odds), kind="stable")
		there = float(self.chance[spot])
		return [(self.tpls[item[i]], float(odds[i]), float(odds[i]) * there) for i in order if odds[i] > 0]

	# --- an item ---------------------------------------------------------------------------------------------
	def has(self, tpl):
		return tpl in self._number

	def chances(self, tpl):
		"""For every spot, the chance that this item is there in a raid (an array)."""
		found = np.zeros(len(self))
		number = self._number.get(tpl)
		if number is None:
			return found
		hits = np.flatnonzero(self.a["loose_item"] == number)
		spots = np.searchsorted(self.a["loose_ends"], hits, side="right") - 1
		found[spots] = self.a["loose_share"][hits]
		found[self.loose:self.loose + self.placed] = self.a["placed_item"] == number
		if len(self._containers):
			kinds = self.a["container_type"][self._containers]
			first = self.loose + self.placed
			for t in np.unique(kinds):
				item, some = self._type(t)
				here = np.flatnonzero(item == number)
				if len(here):
					found[first:][kinds == t] = some[here[0]]
			for c, item in self.a["in_container"]:
				if item == number:
					found[first:][self._containers == c] = 1.0
		return found * self.chance

	def limit(self, tpl):
		"""The most of an item the server puts in one raid on this map, or None when it has no limit."""
		for item, most in self.a["limits"]:
			if self.tpls[item] == tpl:
				return int(most)
		return None

	def expected(self, tpl, chances=None):
		"""How many of an item a raid on this map has on average, counting the server's limit for it."""
		mean = float((self.chances(tpl) if chances is None else chances).sum())
		most = self.limit(tpl)
		if most is None:
			return mean
		# the mean of min(X, most), X being Poisson: many spots, each with a small chance
		term, below, got = float(np.exp(-mean)), 0.0, 0.0
		for n in range(most):
			below += term
			got += n * term
			term *= mean / (n + 1)
		return got + most * (1.0 - below)

	# --- the game's spawn points by id -------------------------------------------------------------------------
	def spot_with_id(self, location_id, forced):
		"""The spot of the map's own spawn point with this locationId (among the forced ones, or the loose loot), or
		None."""
		ids, first = (self.a["placed_id"], self.loose) if forced else (self.a["loose_id"], 0)
		found = np.flatnonzero(ids == location_id) if len(ids) else ()
		return first + int(found[0]) if len(found) else None
