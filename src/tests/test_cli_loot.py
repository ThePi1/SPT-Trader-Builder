"""The base game's loot from the command line (`loot map / item / spot`): read from a made-up SPT install, as the Zones
tab's Loot page gives it, with Settings > Loot's multipliers."""

import json

import pytest

from core.settings import Settings
from maps import mapdata as M
from tests.test_cli import BOLTS, maps, plain_program, run  # noqa: F401 (fixtures)
from tests.test_loot import CONTAINERS, KEY, MEDKIT, QUEST, write_spt

pytest.importorskip("numpy")


@pytest.fixture
def project(tmp_path, maps):
	write_spt(tmp_path / "game")
	(maps / f"bigmap{M.CONTAINERS_SUFFIX}").write_text(json.dumps({"format": M.FORMAT, "containers": CONTAINERS}), encoding="utf-8")
	path = tmp_path / "project.json"
	path.write_text(json.dumps({"quests": "quests.json", "locale": "en.json", "game": "game"}), encoding="utf-8")
	return path


def test_a_maps_loot_is_summed_up(project, maps, capsys):
	code, shown = run(capsys, "--project", project, "--maps", maps, "loot", "map", "--map", "Customs")
	assert code == 0 and shown["map"] == "bigmap" and shown["containers_placed"]
	assert shown["loose_spots"] == 6 and shown["containers"] == 4 and shown["quest_item_spots"] == 3  # (the Christmas spot is left out)
	assert shown["multipliers"] == {"loose": 0.75, "containers": 1.0}


def test_where_an_item_spawns_with_its_real_chance(project, maps, capsys):
	code, found = run(capsys, "--project", project, "--maps", maps, "loot", "item", "Bolts")
	assert code == 0 and found["tpl"] == BOLTS and [m["map"] for m in found["maps"]] == ["bigmap"]
	bolts = found["maps"][0]
	assert bolts["limit"] == 1 and bolts["by_kind"] == {"loose": 3, "container": 4} and bolts["per_raid"] <= 1
	top = bolts["top"][0]
	assert top["id"] == "(1, 0, 1)" and top["chance"] == "100%" and top["kind"] == "loose"  # (probability 1: every raid)
	assert {r["kind"] for r in bolts["top"]} == {"loose", "container"} and all(r["p"] <= 1 for r in bolts["top"])
	code, found = run(capsys, "--project", project, "--maps", maps, "loot", "item", "Bolts", "--map", "Customs", "--kind", "container")
	assert {r["kind"] for r in found["maps"][0]["top"]} == {"container"} and found["maps"][0]["top"][0]["container"]
	code, found = run(capsys, "--project", project, "--maps", maps, "loot", "item", QUEST)
	assert found["maps"][0]["top"][0]["kind"] == "quest_item"
	code, failed = run(capsys, "--project", project, "--maps", maps, "loot", "item", "Bolts", "--map", "Woods")
	assert code == 1 and "hasn't been imported" in failed["error"]


def test_what_a_spot_or_container_holds(project, maps, capsys):
	code, shown = run(capsys, "--project", project, "--maps", maps, "loot", "spot", "--map", "Customs", "--at", "5,5")
	spot = shown["spots"][0]
	assert code == 0 and spot["id"] == "(5, 0, 5)" and spot["distance"] == 0 and spot["pool"] == 2
	assert [i["tpl"] for i in spot["items"]] == [MEDKIT, BOLTS] and spot["items"][0]["when_there"] == "75%"
	code, shown = run(capsys, "--project", project, "--maps", maps, "loot", "spot", "--map", "Customs", "--id", "sure")
	sure = shown["spots"][0]
	assert code == 0 and sure["kind"] == "container" and sure["items"][0]["tpl"] == KEY and sure["items"][0]["in_a_raid"] == "100%"
	code, failed = run(capsys, "--project", project, "--maps", maps, "loot", "spot", "--map", "Customs", "--at", "-50,-50")
	assert code == 1 and "--radius" in failed["error"]


def test_the_multipliers_in_settings_change_the_chances(project, maps, capsys, monkeypatch):
	_code, before = run(capsys, "--project", project, "--maps", maps, "loot", "map", "--map", "Customs")
	monkeypatch.setattr("cli.workspace.Settings.load", classmethod(lambda cls, path=None: Settings({"loose_loot_multipliers": "bigmap=1.5"})))
	code, after = run(capsys, "--project", project, "--maps", maps, "loot", "map", "--map", "Customs")
	assert code == 0 and after["multipliers"] == {"loose": 1.5, "containers": 1.0, "from_settings": ["loose"]}
	assert after["loose_per_raid"] > before["loose_per_raid"]


def test_without_an_spt_install_there_is_no_loot(maps, capsys, tmp_path):
	path = tmp_path / "plain.json"
	path.write_text(json.dumps({"quests": "quests.json", "locale": "en.json"}), encoding="utf-8")
	code, failed = run(capsys, "--project", path, "--maps", maps, "loot", "map", "--map", "Customs")
	assert code == 1 and "No SPT install" in failed["error"]
