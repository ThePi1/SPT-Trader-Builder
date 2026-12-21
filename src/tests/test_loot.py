"""The base game's loot on a map (maps.loot): reading SPT's files, how likely things are in a raid (against a simulation of
what the server does), the copy kept beside the maps, and the containers' places from the game's scenes. The SPT install
is a made-up one, so the tests need neither SPT nor the game."""

import json
import struct

import pytest

np = pytest.importorskip("numpy")

from core.gamedata import database_in
from maps import loot as L
from maps import mapdata as M
from maps import unity as U
from tests.test_map_geometry import _serialized, _string

MEDKIT, BOLTS, KEY, CRATE = "5755356824597772cb798962", "57347c5b245977448d35f6e1", "5780cf7f2459777de4559322", "578f8778245977358849a9b5"
QUEST, OTHER_QUEST = "5938188786f77474f723e87f", "5938878586f7741b797c562f"
ORNAMENT = "5df8a6a186f77412640e2e80"  # (a Christmas tree ornament: never loot outside the event)


def spot(at, probability, items, name="spot", always=False, places=(), turn=(0, 0, 0), **template):
	"""A spawn point as looseLoot.json has them. items: {item id: relative probability}."""
	keys = {tpl: str(1000 + i) for i, tpl in enumerate(items)}
	vec = lambda v: dict(zip("xyz", v))
	return {
		"locationId": "(" + ", ".join(str(v) for v in at) + ")", "probability": probability,
		"template": {
			"Id": f"{name} [{at}]" if not always else name, "useGravity": True, "randomRotation": False, "Position": vec(at), "Rotation": vec(turn),
			"IsAlwaysSpawn": always, "IsGroupPosition": bool(places),
			"GroupPositions": [{"Name": "p", "Weight": w, "Position": vec(p), "Rotation": vec((0, 0, 0))} for p, w in places],
			"Items": [{"composedKey": keys[tpl], "_id": f"{i:024x}", "_tpl": tpl} for i, tpl in enumerate(items)], **template,
		},
		"itemDistribution": [{"composedKey": {"key": keys[tpl]}, "relativeProbability": w} for tpl, w in items.items()],
	}


def container(name, probability, tpl=CRATE, always=False):
	return {"probability": probability, "template": {"Id": name, "IsAlwaysSpawn": always, "Position": {"x": 0, "y": 0, "z": 0}, "Items": [{"_id": "1" * 24, "_tpl": tpl}]}}


def write_spt(game, location="bigmap"):
	"""An SPT install in a game folder, with the loot of one map; gives its database folder."""
	database = game / "SPT_Runtime" / "SPT_Data" / "database"
	folder, configs = database / "locations" / location.lower(), database.parent / "configs"
	folder.mkdir(parents=True)
	configs.mkdir()
	files = {
		folder / "looseLoot.json": {
			"spawnpointCount": {"mean": 4, "std": 0},
			"spawnpoints": [
				spot((5, 0, 5), 0.5, {MEDKIT: 3, BOLTS: 1}, turn=(0, 90, 0)),
				spot((15, 0, 5), 0.25, {BOLTS: 1}),
				spot((10, 0, 15), 0.25, {ORNAMENT: 9, MEDKIT: 1}, places=(((10, 0, 15), 3), ((12, 0, 15), 1))),
				spot((1, 0, 1), 1.0, {BOLTS: 1}),
				spot((3, 0, 3), 0.9, {ORNAMENT: 1}, name="Christmas_tree"),
				spot((18, 0, 1), 0.75, {KEY: 1}, name="the key", always=True),
				spot((18, 0, 3), 0.25, {KEY: 1}, name="the key", always=True),
			],
			"spawnpointsForced": [spot((7, 0, 7), 1, {QUEST: 1}), {**spot((8, 0, 8), 0.4, {OTHER_QUEST: 1}, name="moves", always=True)}, spot((9, 0, 9), 0.1, {OTHER_QUEST: 1}, name="moves", always=True)],
		},
		folder / "staticContainers.json": {
			"staticWeapons": [], "staticForced": [{"containerId": "sure", "itemTpl": KEY}],
			"staticContainers": [container("sure", 1), container("a", 0.6), container("b", 0.2), container("loner", 0.4), container("xmas", 0.5), container("lost", 1)],
		},
		folder / "staticLoot.json": {CRATE: {
			"itemcountDistribution": [{"count": 0, "relativeProbability": 1}, {"count": 2, "relativeProbability": 3}],
			"itemDistribution": [{"tpl": MEDKIT, "relativeProbability": 3}, {"tpl": BOLTS, "relativeProbability": 1}, {"tpl": ORNAMENT, "relativeProbability": 5}],
		}},
		folder / "statics.json": {
			"containersGroups": {"pair": {"minContainers": 1, "maxContainers": 1}},
			"containers": {"a": {"groupId": "pair"}, "b": {"groupId": "pair"}, "loner": {"groupId": ""}, "xmas": {"groupId": ""}},
		},
		configs / "location.json": {
			"looseLootMultiplier": {location.lower(): 0.75}, "staticLootMultiplier": {location.lower(): 1}, "lootMaxSpawnLimits": {location.lower(): {BOLTS: 1}},
			"containerRandomisationSettings": {"enabled": True, "maps": {location.lower(): True}, "containerTypesToNotRandomise": []},
		},
		configs / "item.json": {"lootableItemBlacklist": []},
		configs / "seasonalevents.json": {"christmasContainerIds": ["xmas"]},
	}
	for path, data in files.items():
		path.write_text(json.dumps(data), encoding="utf-8")
	return database


CONTAINERS = {"sure": [2.0, 0.0, 10.0], "a": [4.0, 0.0, 10.0], "b": [6.0, 0.0, 10.0], "loner": [8.0, 0.0, 10.0]}


def imported(folder, containers=CONTAINERS, location="bigmap"):
	"""An imported map with nothing but its containers (None: imported before they were)."""
	folder.mkdir(exist_ok=True)
	(folder / f"{location}.json").write_text(json.dumps({"format": M.FORMAT, "location": location}), encoding="utf-8")
	if containers is not None:
		(folder / f"{location}{M.CONTAINERS_SUFFIX}").write_text(json.dumps({"format": M.FORMAT, "containers": containers}), encoding="utf-8")
	return M.MapData.load(location, folder)


@pytest.fixture
def database(tmp_path):
	return write_spt(tmp_path / "game")


@pytest.fixture
def loot(tmp_path, database):
	return L.load(imported(tmp_path / "maps"), database)


def test_spts_database_is_found_in_a_game_folder_and_must_have_the_maps_loot(tmp_path, database):
	assert database_in(tmp_path / "game") == database and database_in(tmp_path) is None and database_in(None) is None
	assert L.loot_database([None, tmp_path, database], "bigmap") == database and L.loot_database([database], "Woods") is None


def test_the_spots_are_the_loose_loot_the_quest_items_and_the_containers_whose_place_is_known(loot):
	assert (loot.loose, loot.placed, len(loot)) == (6, 3, 13)  # (without the Christmas spot, the Christmas container and the one with no known place)
	assert loot.kind.tolist() == [L.LOOSE] * 6 + [L.PLACED] * 3 + [L.CONTAINER] * 4
	assert loot.at[0].tolist() == [5, 0, 5] and loot.turn(0) == (0, 90, 0) and loot.gravity(0) and not loot.random_turn(0)
	assert [loot.location_id(i) for i in (0, 6, 9)] == ["(5, 0, 5)", "(7, 0, 7)", "sure"] and loot.container_type(9) == CRATE and loot.container_type(0) is None
	assert loot.at[10].tolist() == [4, 0, 10]
	assert [tpl for tpl, _there, _raid in loot.items(2)] == [MEDKIT]  # (no Christmas ornament)
	assert loot.places(2) == [(10, 0, 15), (12, 0, 15)] and loot.places(0) == [(5, 0, 5)]
	assert sorted(loot.dots_share[loot.dots_spot == 2].tolist()) == [0.25, 0.75] and len(loot.dots_at) == 14
	assert loot.spot_with_id("(5, 0, 5)", forced=False) == 0 and loot.spot_with_id("(7, 0, 7)", forced=True) == 6
	assert loot.spot_with_id("(5, 0, 5)", forced=True) is None and loot.spot_with_id("nowhere", forced=False) is None


def test_whats_always_there_comes_every_raid_or_shares_one_a_raid_with_those_of_its_id(loot):
	assert loot.chance[3] == 1.0  # (probability 1)
	assert loot.chance[[4, 5]].tolist() == [0.75, 0.25] and loot.alternatives(4) == 2 and loot.alternatives(0) == 1
	assert loot.chance[6] == 1.0 and loot.alternatives(6) == 1
	assert loot.chance[[7, 8]].tolist() == pytest.approx([0.8, 0.2]) and loot.alternatives(8) == 2


def test_an_items_chance_is_the_spots_times_its_share_and_a_limit_counts(loot):
	there = loot.chance[0]
	assert loot.items(0) == [(MEDKIT, 0.75, pytest.approx(0.75 * there)), (BOLTS, 0.25, pytest.approx(0.25 * there))]
	sure = {tpl: (odds, raid) for tpl, odds, raid in loot.items(9)}
	assert sure[KEY] == (1.0, 1.0)  # (put in that container every raid)
	assert loot.holds(9) == pytest.approx(1.5) and sure[MEDKIT][0] == pytest.approx(0.75, abs=0.01)  # (two kinds of item, both in it when it has two: 3 in 4)
	medkit = loot.chances(MEDKIT)
	assert medkit[0] == pytest.approx(0.75 * there) and medkit[2] == pytest.approx(loot.chance[2]) and medkit[1] == 0 and medkit[9] == pytest.approx(sure[MEDKIT][0])
	assert loot.chances(KEY)[[4, 5, 9, 10]].tolist() == [0.75, 0.25, 1.0, 0.0] and not loot.chances("unknown").any()
	assert loot.limit(BOLTS) == 1 and loot.limit(MEDKIT) is None
	assert loot.expected(MEDKIT) == pytest.approx(medkit.sum()) and 0.5 < loot.expected(BOLTS) < 1.0 < loot.chances(BOLTS).sum()


def test_the_chances_of_loose_loot_match_the_servers_draw():
	"""The server draws round(multiplier x a normal number) spots one by one, weighted, without putting back: the same as
	the smallest of exponential numbers over the weights. The probability itself is far from the chance."""
	rng = np.random.default_rng(3)
	weights = rng.gamma(0.6, 0.1, size=600) + 1e-4
	mean, std, multiplier, raids = 60.0, 25.0, 2.5, 4000
	hits = np.zeros(len(weights))
	for _ in range(raids):
		size = -1.0
		while size < 0:
			size = rng.normal(mean, std)
		count = min(round(multiplier * size), len(weights) - 1)
		if count:
			hits[np.argpartition(rng.exponential(size=len(weights)) / weights, count - 1)[:count]] += 1
	chance = L.chance_at(L.draw_rates(weights, 0, mean, std, multiplier), weights)
	assert np.abs(hits / raids - chance).max() < 0.045 and np.abs(hits / raids - chance).mean() < 0.01
	assert np.abs(hits / raids - weights).mean() > 0.05


def test_the_chances_of_containers_match_the_servers_draw_which_puts_them_back():
	rng = np.random.default_rng(4)
	count, raids = 40, 6000
	probability = rng.uniform(0.05, 0.95, count)
	always, group = np.arange(count) < 3, np.where(np.arange(count) < 20, 0, np.where(np.arange(count) < 25, 1, -1))
	low, high = np.array([2, 5]), np.array([6, 9])
	seen = np.zeros(count)
	for _ in range(raids):
		here = always.copy()
		for g in (0, 1):
			mine = np.flatnonzero(~always & (group == g))
			n = rng.integers(low[g], high[g] + 1)
			here[mine if n > len(mine) else rng.choice(mine, size=n, p=probability[mine] / probability[mine].sum())] = True
		free = np.flatnonzero(group < 0)
		through = free[rng.integers(1, 100, size=len(free)) <= probability[free] * 100]
		if len(through):
			here[rng.choice(through, size=len(through), p=probability[through] / probability[through].sum())] = True
		seen += here
	chance = L.container_chances(probability, always, group, low, high)
	assert np.abs(seen / raids - chance).max() < 0.04
	assert (chance[:3] == 1.0).all() and np.abs(seen / raids - probability)[25:].mean() > 0.1  # (the number listed is no chance)


def test_the_chance_of_a_spawn_a_mod_adds_is_among_the_maps_own(loot):
	assert loot.chance_of(1.0) == 1.0 and 0 < loot.chance_of(0.1) < loot.chance_of(0.5) < 1.0
	assert loot.chance_of(0.5, [0.5]) == loot.chance_of(0.5)
	assert loot.chance_of(0.5, [0.5, 0.9, 0.9]) < loot.chance_of(0.5)  # (more to draw from)
	assert loot.chance_of(0.5) < loot.chance[0]  # (the map's own spot of 0.5, with one less to share with)


def test_the_loot_is_kept_beside_the_map_until_spts_files_change(tmp_path, database, monkeypatch):
	mapdata, said = imported(tmp_path / "maps"), []
	first = L.load(mapdata, database, lambda text, fraction: said.append(fraction))
	kept = L.path_of(mapdata)
	assert kept.name == "bigmap.loot.npz" and kept.is_file() and said == sorted(said) and said
	read = L.read_files
	monkeypatch.setattr(L, "read_files", lambda *a: pytest.fail("read again"))
	again = L.load(M.MapData.load("bigmap", tmp_path / "maps"), database)
	assert again.chance.tolist() == first.chance.tolist() and again.items(0) == first.items(0) and again.location_id(9) == "sure"
	monkeypatch.setattr(L, "read_files", read)
	path = database / "locations" / "bigmap" / "looseLoot.json"
	data = json.loads(path.read_text(encoding="utf-8"))
	data["spawnpoints"].pop()
	path.write_text(json.dumps(data), encoding="utf-8")
	assert L.load(mapdata, database).loose == 5  # (made again)
	kept.write_bytes(b"not a file of ours")
	assert L.load(mapdata, database).loose == 5 and len(kept.read_bytes()) > 100


def test_a_map_imported_before_its_containers_were_still_has_its_loose_loot(tmp_path, database):
	loot = L.load(imported(tmp_path / "maps", containers=None), database)
	assert not loot.has_places and (loot.loose, loot.placed, len(loot)) == (6, 3, 9) and not loot.chances(CRATE).any()


def test_files_that_are_missing_or_odd_leave_out_what_they_would_say(tmp_path, database):
	folder = database / "locations" / "bigmap"
	for name in ("staticContainers.json", "staticLoot.json", "statics.json"):
		(folder / name).unlink()
	(database.parent / "configs" / "location.json").write_text("[]", encoding="utf-8")
	loot = L.load(imported(tmp_path / "maps"), database)
	assert len(loot) == 9 and loot.limit(BOLTS) is None and 0 < loot.chance[0] < 1


def test_chances_are_said_as_people_read_them():
	assert [L.percent(v) for v in (0, 0.000001, 0.00054, 0.0012, 0.054, 0.0996, 0.43, 0.994, 0.995, 0.997, 0.9995, 0.99995, 0.9999999, 1)] == [
		"0%", "under 0.001%", "0.054%", "0.12%", "5.4%", "10%", "43%", "99%", "99.5%", "99.7%", "99.95%", "99.995%", "over 99.999%", "100%",
	]


# --- the containers' places --------------------------------------------------------------------------------

class _AllContainers:
	"""Stands in for the scripts' class names: every script is a loot container."""

	def class_of(self, sf, script_index):
		return M.CONTAINER_CLASS


def test_containers_are_found_in_a_scene_by_their_id_at_their_objects_place(tmp_path):
	"""The id is the first text that isn't an item id, with the container's item id after it; a locked one's key comes
	before. The texts of the object after it in the file aren't taken for its own."""
	def behaviour(game_object, fields):
		return struct.pack("<iq", 0, game_object) + struct.pack("<I", 1) + struct.pack("<iq", 0, 0) + _string("") + fields

	def game_object(transform, name):
		return struct.pack("<i", 1) + struct.pack("<iq", 0, transform) + struct.pack("<I", 0) + _string(name) + struct.pack("<HB", 0, 1)

	def transform(owner, position):
		return struct.pack("<iq", 0, owner) + struct.pack("<4f", 0, 0, 0, 1) + struct.pack("<3f", *position) + struct.pack("<3f", 1, 1, 1) + struct.pack("<i", 0) + struct.pack("<iq", 0, 0)

	numbers = struct.pack("<iii4f", 0, 15, 0, 0.5, 80.0, 0.0, -1.0)
	objects = []
	for i, fields in enumerate((
		numbers + _string("container_yard_00012") + numbers + _string(CRATE) + numbers,
		struct.pack("<i", 0) + _string(KEY) + struct.pack("<i", 1) + _string("n1") + numbers + _string(CRATE),
		numbers,  # (no id: the next object's isn't its)
		numbers + _string("not_a_container"),
	)):
		base = 10 * (i + 1)
		objects += [(base, U.GAME_OBJECT, game_object(base + 1, "crate")), (base + 1, U.TRANSFORM, transform(base, (i, 2 * i, 3))), (base + 2, U.MONO_BEHAVIOUR, behaviour(base, fields))]
	path = tmp_path / "level1"
	path.write_bytes(_serialized(objects))
	with U.SerializedFile(path) as sf:
		assert M.scene_containers(sf, _AllContainers()) == {"container_yard_00012": (0, 0, 3), "n1": (1, 2, 3)}
