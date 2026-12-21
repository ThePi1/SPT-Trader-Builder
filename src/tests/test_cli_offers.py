"""Trader offers on their own from the command line (`offers list / add / change / remove`), with schema.assort as quest
unlocks use it, and what `package` writes of them: a base-game trader's new offers in db/CustomAssortSchemes (which
WTT-CommonLib merges into the trader), never a mod's own trader's assort, nor offers the base game has."""

import json

import pytest

from tests.test_cli import BOLTS, PRAPOR, ROUBLES, SUPPLY_RUN, maps, plain_program, project, run  # noqa: F401 (fixtures)

SCREW_NUTS, DOLLARS = "57347c77245977448d35f6e2", "5696686a4bdc2da3298b456a"


def _assort(project):
	return json.loads((project.parent / "assort.json").read_text(encoding="utf-8"))


def test_an_offer_is_added_changed_and_removed(project, capsys):
	code, added = run(capsys, "--project", project, "offers", "add", "--item", "Bolts", "--barter", "Screw nuts=2", "--level", "2", "--buy-limit", "5")
	assert code == 0 and added["written"] == [] and not (project.parent / "assort.json").exists()
	offer = added["offer"]
	assert offer["tpl"] == BOLTS and offer["loyaltyLevel"] == 2 and offer["buyLimit"] == 5 and offer["unlimited"]
	assert offer["price"] == [[{"item": "Screw nuts", "tpl": SCREW_NUTS, "count": 2}]] and added["problems"] == []
	code, added = run(capsys, "--project", project, "offers", "add", "--item", "Bolts", "--price", "12000", "--id", "a" * 24, "--write")
	assert code == 0 and added["offer"]["id"] == "a" * 24 and _assort(project)["barter_scheme"]["a" * 24] == [[{"count": 12000, "_tpl": ROUBLES}]]
	assert _assort(project)["items"][0]["parentId"] == "hideout" and _assort(project)["loyal_level_items"]["a" * 24] == 1
	code, changed = run(capsys, "--project", project, "offers", "change", "Bolts", "--price", "40", "--currency", "dollars", "--stack", "50", "--buy-limit", "0", "--write")
	assert code == 0 and changed["before"]["price"][0][0]["count"] == 12000
	assert changed["offer"]["price"] == [[{"item": "Dollars", "tpl": DOLLARS, "count": 40}]] and changed["offer"]["stack"] == 50 and "buyLimit" not in changed["offer"]
	code, listed = run(capsys, "--project", project, "offers", "list")
	assert code == 0 and listed["count"] == 1 and listed["trader"] == PRAPOR
	code, removed = run(capsys, "--project", project, "offers", "remove", "a" * 24, "--write")
	assert code == 0 and removed["removed"]["id"] == "a" * 24 and _assort(project)["items"] == []


def test_a_bad_offer_says_what_is_wrong_and_changes_nothing(project, capsys):
	code, failed = run(capsys, "--project", project, "offers", "add", "--item", "No such thing at all", "--price", "5")
	assert code == 1 and "no item is called" in failed["problems"][0]
	code, failed = run(capsys, "--project", project, "offers", "add", "--item", "Bolts")
	assert code == 1 and "--price" in failed["error"]
	code, failed = run(capsys, "--project", project, "offers", "change", "Bolts", "--price", "5")
	assert code == 1 and "no offer" in failed["error"]


def test_removing_an_offer_drops_its_quest_locks_and_names_the_unlock_left(project, capsys, tmp_path):
	spec = tmp_path / "spec.json"
	spec.write_text(json.dumps(SUPPLY_RUN), encoding="utf-8")
	_code, added = run(capsys, "--project", project, "quest", "add", spec, "--write")
	offer = added["locks"][0]["offer"]
	code, listed = run(capsys, "--project", project, "offers", "list")
	assert listed["offers"][0]["locks"] == [{"section": "success", "quest": added["quests"][0]["id"], "name": "Supply run"}]
	code, removed = run(capsys, "--project", project, "offers", "remove", offer, "--write")
	assert code == 0 and removed["locks_removed"][0]["section"] == "success" and "Supply run" in removed["note_rewards"][0]
	locks = json.loads((tmp_path / "questassort.json").read_text(encoding="utf-8"))
	assert locks["success"] == {} and any("no offer for it" in p["message"] for p in removed["problems"])


def test_package_writes_only_a_base_game_traders_new_offers(project, capsys, tmp_path, monkeypatch):
	run(capsys, "--project", project, "offers", "add", "--item", "Bolts", "--price", "100", "--id", "a" * 24, "--write")
	run(capsys, "--project", project, "offers", "add", "--item", "Screw nuts", "--price", "100", "--id", "b" * 24, "--write")
	own = {"items": [{"_id": "b" * 24, "_tpl": SCREW_NUTS, "parentId": "hideout", "slotId": "hideout"}], "barter_scheme": {}, "loyal_level_items": {}}
	monkeypatch.setattr("cli.offers.base_game_assort", lambda ws, trader: own)  # (Prapor sells the screw nuts offer already)
	out_dir = tmp_path / "mod"
	code, result = run(capsys, "--project", project, "package", "--out", out_dir, "--write")
	schemes = json.loads((out_dir / "db" / "CustomAssortSchemes" / "assort.json").read_text(encoding="utf-8"))
	assert code == 0 and list(schemes[PRAPOR]["barter_scheme"]) == ["a" * 24] and any("sells already" in n for n in result["notes"])
	config = json.loads(project.read_text(encoding="utf-8"))
	project.write_text(json.dumps(dict(config, trader="c" * 24)), encoding="utf-8")  # (a mod's own trader: its assort goes with it)
	code, result = run(capsys, "--project", project, "package", "--out", tmp_path / "mod2")
	assert code == 1 and "nothing to package" in result["error"]
