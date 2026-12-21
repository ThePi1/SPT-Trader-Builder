"""Item spawns from the command line: `spawns list / check / make / change / remove`, the spawn checks in `check` (as the
Zones tab runs them, the base game's loot included when an SPT install has it), `project init` finding a mod's spawn
files and `package` writing the spawn file where WTT-CommonLib reads it. Made-up maps, mod and SPT install."""

import json

import pytest

from tests.test_cli import BOLTS, PRAPOR, SUPPLY_RUN, maps, plain_program, run  # noqa: F401 (fixtures)
from tests.test_loot import QUEST, write_spt
from tests.test_projects import TRADER, mod  # noqa: F401 (a fixture)

pytest.importorskip("numpy")


@pytest.fixture
def project(tmp_path):
	path = tmp_path / "project.json"
	path.write_text(json.dumps({
		"quests": "quests.json", "locale": "en.json", "trader": "Prapor",
		"spawns": "db/CustomLootspawns/CustomSpawnpointsForced/spawns.json",
	}), encoding="utf-8")
	return path


def _spawn_file(tmp_path):
	return tmp_path / "db" / "CustomLootspawns" / "CustomSpawnpointsForced" / "spawns.json"


def test_a_spawn_is_made_on_the_floor_checked_changed_and_removed(project, maps, capsys, tmp_path):
	base = ("--project", project, "--maps", maps, "spawns")
	code, made = run(capsys, *base, "make", "--map", "Customs", "--item", "Bolts", "--at", "10,12", "--count", "3")
	assert code == 0 and not _spawn_file(tmp_path).exists() and "--write" in made["note"]
	assert made["spawn"]["position"] == [10, 1.1, 12] and made["spawn"]["item"] == BOLTS and made["spawn"]["always"]  # (0.1 m above the floor: it falls onto it)
	assert made["errors"] == [] and made["warnings"] == [] and made["record"]["template"]["Items"][0]["upd"] == {"StackObjectsCount": 3}
	code, made = run(capsys, *base, "make", "--map", "Customs", "--item", "Bolts", "--at", "10,12", "--name", "bolts", "--write")
	assert code == 0 and made["written"] == [str(_spawn_file(tmp_path))]
	data = json.loads(_spawn_file(tmp_path).read_text(encoding="utf-8"))
	assert list(data) == ["bigmap"] and data["bigmap"][0]["template"]["Id"].startswith("bolts [")
	code, listed = run(capsys, *base, "list")
	assert code == 0 and listed["forced"] and [s["item_name"] for s in listed["spawns"]] == ["Bolts"]
	spawn_id = listed["spawns"][0]["id"]
	code, changed = run(capsys, *base, "change", "bolts", "--at", "30,30", "--yaw", "90", "--no-gravity", "--write")
	assert code == 0 and changed["spawn"]["position"] == [30, 1, 30] and changed["spawn"]["yaw"] == 90 and not changed["spawn"]["gravity"]
	assert changed["spawn"]["id"] == spawn_id and changed["spawn"]["locationId"] == "(30, 1, 30)"  # (the locationId follows the position)
	code, checked = run(capsys, *base, "check", "--all")
	assert code == 0 and checked["results"][0]["errors"] == [] and checked["results"][0]["spawn"] == spawn_id
	code, removed = run(capsys, *base, "remove", "bigmap:0", "--write")
	assert code == 0 and removed["removed"]["id"] == spawn_id
	assert json.loads(_spawn_file(tmp_path).read_text(encoding="utf-8")) == {}
	code, failed = run(capsys, *base, "remove", "bolts")
	assert code == 1 and "no spawn" in failed["error"]


def test_a_spawn_off_the_floor_map_needs_its_height(project, maps, capsys):
	base = ("--project", project, "--maps", maps, "spawns", "make", "--map", "Woods", "--item", "Bolts")
	code, failed = run(capsys, *base, "--at", "5,5")
	assert code == 1 and "isn't imported" in failed["error"]
	code, made = run(capsys, *base, "--at", "5,5,2.5", "--exact")
	assert code == 0 and made["spawn"]["position"] == [5, 2.5, 5] and made["spawn"]["map"] == "woods"


def test_check_reports_the_spawn_files_problems_as_zone_problems_are(project, maps, capsys, tmp_path):
	path = _spawn_file(tmp_path)
	path.parent.mkdir(parents=True)
	run(capsys, "--project", project, "--maps", maps, "spawns", "make", "--map", "Customs", "--item", "Bolts", "--at", "10,12", "--write")
	data = json.loads(path.read_text(encoding="utf-8"))
	data["customs_typo"] = [data["bigmap"][0], "broken"]
	path.write_text(json.dumps(data), encoding="utf-8")
	code, checked = run(capsys, "--project", project, "--maps", maps, "check")
	spawns = [p for p in checked["problems"] if p["file"] == "spawns.json"]
	assert code == 0 and checked["summary"]["spawn_file"] == str(path)
	assert {"level": "error", "file": "spawns.json", "path": ["customs_typo", 1], "message": "Every entry must be an object"} in spawns
	typo = [p for p in spawns if "customs_typo #0" in p.get("where", "")]
	assert typo and "WTT won't find the map" in typo[0]["message"] and typo[0]["level"] == "error"
	assert not [p for p in spawns if "bigmap" in p.get("where", "") and p["level"] == "error"]


def test_the_spawn_checks_know_the_base_games_loot_when_an_spt_install_has_it(project, maps, capsys, tmp_path):
	write_spt(tmp_path / "game")
	config = json.loads(project.read_text(encoding="utf-8"))
	project.write_text(json.dumps(dict(config, game="game")), encoding="utf-8")
	base = ("--project", project, "--maps", maps, "spawns", "make", "--map", "Customs", "--item", "Bolts")
	code, made = run(capsys, *base, "--at", "7,7,0", "--exact")
	assert code == 0 and any("base game has a forced spawn" in e for e in made["errors"])  # (the quest item's spot, (7, 0, 7))
	code, refused = run(capsys, *base, "--at", "7,7,0", "--exact", "--write")
	assert code == 1 and "--force" in refused["error"] and not _spawn_file(tmp_path).exists()
	loose = tmp_path / "loose.json"
	loose.write_text(json.dumps(dict(config, game="game", spawns="db/CustomLootspawns/CustomSpawnpoints/loose.json")), encoding="utf-8")
	code, made = run(capsys, "--project", loose, "--maps", maps, "spawns", "make", "--map", "Customs", "--item", "Bolts", "--at", "12,12", "--chance", "0.5")
	assert code == 0 and not made["spawn"]["always"] and any("of raids" in n for n in made["notes"])  # (its real chance, among the map's own loose loot)
	assert QUEST  # (the forced spot above is this quest item's)


def test_project_init_finds_the_mods_spawn_files(mod, capsys):
	forced = mod / "db" / "CustomLootspawns" / "CustomSpawnpointsForced" / "quest_items.json"
	loose = mod / "db" / "CustomLootspawns" / "CustomSpawnpoints" / "extra.json"
	for path in (forced, loose):
		path.parent.mkdir(parents=True)
		path.write_text(json.dumps({"bigmap": []}), encoding="utf-8")
	code, result = run(capsys, "project", "init", "--mod", mod, "--out", mod / "projects")
	config = next(p["config"] for p in result["projects"] if p["file"].endswith("project.courier.json"))
	assert code == 0 and config["spawns"] == "../db/CustomLootspawns/CustomSpawnpointsForced/quest_items.json"
	assert "../db/CustomLootspawns/CustomSpawnpoints/extra.json" in config["references"]
	assert any("2 spawn files" in n for n in result["notes"])


def test_package_writes_the_spawn_file_in_the_folder_it_belongs_in(project, maps, capsys, tmp_path):
	spec = tmp_path / "spec.json"
	spec.write_text(json.dumps(dict(SUPPLY_RUN, rewards={"success": []})), encoding="utf-8")
	run(capsys, "--project", project, "--maps", maps, "quest", "add", spec, "--write")
	run(capsys, "--project", project, "--maps", maps, "spawns", "make", "--map", "Customs", "--item", "Bolts", "--at", "10,12", "--write")
	out_dir = tmp_path / "mod"
	code, result = run(capsys, "--project", project, "--maps", maps, "package", "--out", out_dir, "--write")
	written = out_dir / "db" / "CustomLootspawns" / "CustomSpawnpointsForced" / "spawns.json"
	assert code == 0 and str(written) in result["files"] and any("CreateCustomLootSpawns" in n for n in result["notes"])
	assert json.loads(written.read_text(encoding="utf-8")) == json.loads(_spawn_file(tmp_path).read_text(encoding="utf-8"))
	assert (out_dir / "db" / "CustomQuests" / PRAPOR / "Quests" / "quests.json").is_file() and TRADER
