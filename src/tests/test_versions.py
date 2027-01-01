"""The SPT versions the program makes files for (core.versions): what each has, what differs between them, and moving
quests from one to another (schema.convert)."""

import copy
import json

import numpy as np
import pytest

from cli.workspace import ProjectError, Workspace
from core import versions
from core.gamedata import GameData, location_ids
from core.settings import Settings, SettingsError, validate as validate_settings
from maps import loot as L
from maps import mapdata as M
from maps import spawns, zones
from schema import choices, convert, registry, server, validate
from schema.issues import ERROR, WARNING, errors
from schema.quest import make_quest

PRAPOR = "54cb50c76803fa8b248b4571"


def quest_with(*tasks, rewards=()):
	quest = make_quest(name="Test", trader_id=PRAPOR)
	quest["conditions"]["AvailableForFinish"] += tasks
	quest["rewards"]["Success"] += rewards
	return quest


def plant(**keys):
	task = registry.new_item("task", "LeaveItemAtLocation")
	task["target"] = ["5991b51486f77447b112d44f"]
	return {**task, **keys}


def database(folder, version, quests=None, locale=None):
	"""An SPT_Data/database folder that is this version's, with these quests and this English text."""
	(folder / "templates").mkdir(parents=True)
	(folder / "locales" / "global").mkdir(parents=True)
	(folder / "templates" / "quests.json").write_text(json.dumps(quests or {}), encoding="utf-8")
	(folder / "locales" / "global" / "en.json").write_text(json.dumps(locale or {}), encoding="utf-8")
	if version == "5.0":
		(folder / "templates" / "questVariables.json").write_text("{}", encoding="utf-8")
	return folder


# --- the versions -----------------------------------------------------------------------------------------

def test_every_version_has_all_its_files(version):
	for name in ("game.json", "traders.json", "server_models.json", "vanilla_profile.json", "database/templates/quests.json", "database/locales/global/en.json"):
		assert version.file(name).is_file(), name
	assert versions.detect(version.database) in (version, versions.get("4.1"))  # (the bundled copy has only the files the program reads)
	game = GameData(None, "en")
	assert len(game.vanilla_quests) > 500 and len(game.items) > 4000
	assert {q["traderId"] for q in game.vanilla_quests.values()} <= set(game.traders) | {"67f7af56c117b6140af2a607"}


def test_which_version_is_chosen(tmp_path, monkeypatch):
	old, new = database(tmp_path / "old", "4.1"), database(tmp_path / "new", "5.0")
	assert versions.detect(old).key == "4.1" and versions.detect(new).key == "5.0" and versions.detect(tmp_path) is None and versions.detect(None) is None
	assert versions.choose("auto", new).key == "5.0" and versions.choose("auto", old).key == "4.1" and versions.choose("4.1", new).key == "4.1"
	monkeypatch.setattr(versions, "NEWEST", versions.ALL[-1])
	assert versions.choose("auto").key == "5.0"  # (no database folder: the newest)
	with pytest.raises(versions.UnknownVersion):
		versions.choose("3.11")
	assert versions.of_client("0.16.9.40743").key == "4.1" and versions.of_client("1.3.5.48982").key == "5.0" and versions.of_client("2.0") is None


def test_the_setting(tmp_path):
	path = tmp_path / "settings.ini"
	path.write_text("[data]\ngame_version = 4.1\n", encoding="utf-8")
	settings = Settings.load(path)
	assert settings.game_version == "4.1" and Settings().game_version == "auto"
	settings.update({"game_version": "5.0"})
	assert Settings.load(path).game_version == "5.0" and "game_version" in validate_settings({"game_version": "6"})
	path.write_text("[data]\ngame_version = 9\n", encoding="utf-8")
	with pytest.raises(SettingsError):
		Settings.load(path)


def test_what_is_read_follows_the_version():
	assert "Icebreaker" not in location_ids() and "Icebreaker" not in M.map_scenes() and "Mr. Kerman" not in GameData(None, "en").traders.values()
	assert spawns.server_map("icebreaker") is None and "pvp-season" not in dict(choices.get("game_modes")) and choices.task_timings() == ("Start", "Finish", "Fail")
	versions.use("5.0")
	assert "Icebreaker" in location_ids() and "Icebreaker" in M.map_scenes() and "Mr. Kerman" in GameData(None, "en").traders.values()
	assert spawns.server_map("icebreaker") == "Icebreaker" and "pvp-season" in dict(choices.get("game_modes")) and choices.AUTO_START in choices.task_timings()


def test_maps_of_each_version_are_kept_apart(tmp_path, monkeypatch):
	monkeypatch.setattr(M, "MAPS_DIR", tmp_path)
	assert M.maps_dir() == tmp_path  # (where the maps imported before the program knew versions are: SPT 4.1's)
	versions.use("5.0")
	assert M.maps_dir() == tmp_path / "5.0" and M.maps_dir(tmp_path / "mine") == tmp_path / "mine"


def test_another_versions_game_is_not_imported(tmp_path, spt5):
	from tests.test_zones import fake_game

	game = fake_game(tmp_path / "game", "0.16.9.40743")
	(game / "EscapeFromTarkov_Data").mkdir()
	(game / "EscapeFromTarkov_Data" / "globalgamemanagers").write_bytes(b"")
	with pytest.raises(M.WrongVersion, match="game of SPT 4.1.*set to SPT 5.0"):
		M.import_maps(game, tmp_path / "maps")
	assert not (tmp_path / "maps").exists()


# --- what differs in quests -------------------------------------------------------------------------------

def test_where_to_place_something_is_one_zone_in_41_and_a_list_in_50():
	"""The clients' ConditionZone: 4.1's has only zoneId, 5.0's only zoneIds. The other key is never read."""
	assert plant()["zoneId"] == "" and "zoneIds" not in plant()
	assert zones.accepts("task", "PlaceBeacon")[0] == "zoneId"
	quest = quest_with(plant(zoneId="here"))
	assert not errors(validate.validate_quest(quest))
	versions.use("5.0")
	assert plant()["zoneIds"] == [] and "zoneId" not in plant() and zones.accepts("task", "PlaceBeacon")[0] == "zoneIds"
	[issue] = errors(validate.validate_quest(quest))
	assert issue.path[-1] == "zoneId" and "only 'zoneIds'" in issue.message
	quest["conditions"]["AvailableForFinish"][0]["zoneIds"] = ["here"]  # (both keys: it works in both versions)
	assert not errors(validate.validate_quest(quest))


def test_a_quest_from_41_is_converted_to_50(spt5):
	quest = quest_with({**{k: v for k, v in plant().items() if k != "zoneIds"}, "zoneId": "here"})
	for key in ("status", "gameModes", "note"):
		del quest[key]
	before = copy.deepcopy(quest)
	assert {i.path[-1] for i in errors(validate.validate_quest(quest))} == {"status", "gameModes", "note", "zoneId"}
	converted, texts, changes = convert.convert_quest(quest)
	assert quest == before and texts == {} and len(changes) == 2
	assert (converted["status"], converted["gameModes"], converted["note"]) == (0, [], f"{quest['_id']} note")
	task = converted["conditions"]["AvailableForFinish"][0]
	assert task["zoneIds"] == ["here"] and "zoneId" not in task
	assert not errors(validate.validate_quest(converted))
	assert convert.convert_quest(converted) == (converted, {}, [])  # (nothing left to do)


def test_a_quest_from_50_is_converted_to_41_with_its_text():
	quest = quest_with({**{k: v for k, v in plant().items() if k != "zoneId"}, "zoneIds": ["here", "there"]})
	quest["localization"] = {"en": {f"{quest['_id']} name": "Shown"}, "ru": {}}
	converted, texts, changes = convert.convert_quest(quest)
	assert converted["conditions"]["AvailableForFinish"][0]["zoneId"] == "here" and "localization" not in converted
	assert texts["en"] == {f"{quest['_id']} name": "Shown"} and any("only the first of its 2" in c for c in changes)


def test_every_base_quest_converts_without_losing_the_quest(version):
	"""Converting for the version it already is of changes nothing but the few old steps 5.0 kept."""
	quests = GameData(None, "en").vanilla_quests
	converted, _texts, changed = convert.convert_quests(quests)
	needed = {qid for qid, q in quests.items() if errors(validate.validate_quest(q, qid))}
	assert needed <= set(changed) and not any(errors(validate.validate_quest(q, qid)) for qid, q in converted.items())
	if version.key == "5.0":
		assert set(changed) == needed
	# and 4.1's all load in 5.0 once converted, but for kinds of steps that are gone
	versions.use("5.0")
	converted, _texts, _changed = convert.convert_quests(quests)
	assert not [i for qid, q in converted.items() for i in server.check_record(q, "Quest", (qid,)) if i.level == ERROR]


def test_a_kind_only_another_version_has_is_an_error(spt5):
	item, reward = registry.new_item("task", "HasItem"), registry.new_item("reward", "LocationUnlock")
	versions.use("4.1")
	found = errors(validate.validate_quest(quest_with(item, rewards=[reward])))
	assert any("SPT 4.1 doesn't have 'HasItem' (it came with SPT 5.0)" in i.message for i in found)
	assert any("'LocationUnlock'" in i.message for i in found)
	[unknown] = [i for i in validate.validate_quest(quest_with({**item, "conditionType": "Nonsense"})) if "Nonsense" in i.message]
	assert unknown.level == WARNING


def test_the_programs_own_name_for_a_quest_is_no_problem(version):
	quest = make_quest(name="For me", trader_id=PRAPOR)
	assert quest["QuestName"] == "For me" and not [i for i in validate.validate_quest(quest) if "QuestName" in i.path]


def test_text_a_quest_carries_is_found_with_the_locales(tmp_path, spt5):
	"""SPT 5.0's own quests: their text is read with the locale's, over it, in the language asked for."""
	quest = make_quest(trader_id=PRAPOR)
	del quest["QuestName"]
	key = f"{quest['_id']} name"
	quest["localization"] = {"en": {key: "Its own"}, "ru": {key: "Своё"}}
	folder = database(tmp_path / "database", "5.0", {quest["_id"]: quest}, {key: "The locale's", "other": "Other"})
	game = GameData(folder, "en")
	assert game.locale == {key: "Its own", "other": "Other"} and game.quest_name(quest["_id"]) == "Its own"
	assert "localization" not in game.vanilla_quests[quest["_id"]] and game.read_locale("ru")[key] == "Своё"
	assert [i.level for i in validate.validate_quest(quest) if i.path[-1] == "localization"] == [WARNING]  # (in a file of yours)


def test_a_value_of_one_of_several_types(spt5):
	"""C# unions in 5.0's models: an item's place is a grid spot or a number."""
	part = {"_id": "a" * 24, "_tpl": "b" * 24}
	assert not server.check_record({**part, "location": 3}, "Item") and not server.check_record({**part, "location": {"x": 1, "y": 2, "r": "Horizontal"}}, "Item")
	assert server.check_record({**part, "location": "3"}, "Item")


def test_the_graph_says_a_quest_waits_for_a_game_variable(spt5):
	from core.questgraph import node_from

	quest = make_quest(trader_id=PRAPOR)
	quest["conditions"]["AvailableForStart"].append({**registry.new_item("task", "GlobalVariableValue"), "compareMethod": ">=", "target": "6a4b339f18db62e03b4f7ded", "value": 3})
	assert node_from(quest["_id"], quest, "game").notes == ["Game variable 6a4b339f >= 3"]


# --- the command line's projects --------------------------------------------------------------------------

def project(tmp_path, **config):
	path = tmp_path / "project.json"
	path.write_text(json.dumps(config), encoding="utf-8")
	return path


def test_a_projects_version(tmp_path):
	old, new = database(tmp_path / "old", "4.1"), database(tmp_path / "new", "5.0")
	assert Workspace(project(tmp_path, version="5.0"), Settings()).version.key == "5.0" and versions.current().key == "5.0"
	ws = Workspace(project(tmp_path, database=str(new)), Settings())
	assert ws.version.key == "5.0" and ws.sources()["version_from"] == "the project's database"
	assert Workspace(project(tmp_path), Settings({"game_version": "5.0"})).version.key == "5.0"
	assert Workspace(project(tmp_path, version="5.0"), Settings(), version="4.1").version.key == "4.1"
	ws = Workspace(project(tmp_path, version="5.0"), Settings({"database_folder": str(old)}))
	assert ws.database is None and "SPT 5.0.0" in ws.database_from  # (the app's folder is another version's: not for this project)
	for config in ({"version": "5.0", "database": str(old)}, {"version": "1"}):
		with pytest.raises(ProjectError):
			Workspace(project(tmp_path, **config), Settings())


def test_a_spec_with_either_key_works_for_every_version(version, tmp_path):
	from cli import spec as S

	ws = Workspace(project(tmp_path, version=version.key), Settings())
	for given in ({"zoneId": "here"}, {"zoneIds": ["here"]}):
		spec = {"name": "Plant", "trader": "Prapor", "finish": [{"kind": "PlaceBeacon", **given}]}
		quest, _texts, _locks = S.build_quest(spec, ws, S.Resolver(ws))
		task = quest["conditions"]["AvailableForFinish"][0]
		assert (task.get("zoneId"), task.get("zoneIds")) == (("here", None) if version.key == "4.1" else (None, ["here"]))


def test_quests_are_converted_by_the_command_line(tmp_path, capsys):
	from cli.main import main

	quest = quest_with(plant(zoneId="here"))
	quest["localization"] = {"en": {f"{quest['_id']} name": "Shown"}}
	(tmp_path / "quests.json").write_text(json.dumps({quest["_id"]: quest}), encoding="utf-8")
	path = str(project(tmp_path, quests="quests.json", locale="en.json", version="5.0"))
	assert main(["--project", path, "quest", "convert"]) == 0
	result = json.loads(capsys.readouterr().out)
	assert len(result["converted"]) == 1 and result["written"] == [] and "zoneId" in (tmp_path / "quests.json").read_text(encoding="utf-8")
	assert main(["--project", path, "quest", "convert", "--write"]) == 0
	written = json.loads((tmp_path / "quests.json").read_text(encoding="utf-8"))[quest["_id"]]
	assert written["conditions"]["AvailableForFinish"][0]["zoneIds"] == ["here"] and "localization" not in written
	assert json.loads((tmp_path / "en.json").read_text(encoding="utf-8")) == {f"{quest['_id']} name": "Shown"}


# --- how 5.0 draws loot -----------------------------------------------------------------------------------

def test_containers_of_a_group_are_drawn_once_in_50():
	"""Against a simulation of the server's draw (GetContainersByProbability with DrawAndRemove)."""
	rng, p = np.random.default_rng(5), np.array([0.9, 0.5, 0.5, 0.3, 0.2, 0.2, 0.1, 0.1])
	hits, raids = np.zeros(len(p)), 20000
	for size in rng.integers(2, 5, raids):  # (2 to 4 of them)
		hits[rng.choice(len(p), size, replace=False, p=p / p.sum())] += 1
	always, group = np.zeros(len(p), bool), np.zeros(len(p), int)
	chance = L.container_chances(p, always, group, np.array([2]), np.array([4]), put_back=False)
	assert chance == pytest.approx(hits / raids, abs=0.05) and chance.sum() == pytest.approx(3, abs=0.01)
	assert L.container_chances(p, always, group, np.array([2]), np.array([4]), put_back=True).sum() < 2.8  # (4.1: some are drawn twice)
	alone = L.container_chances(np.array([0.4, 0.4]), np.zeros(2, bool), np.array([-1, -1]), np.zeros(0, int), np.zeros(0, int), put_back=False)
	assert alone == pytest.approx([0.4, 0.4], abs=0.01)  # (in no group: just its own chance)


def test_what_is_always_there_needs_luck_and_counts_in_50(tmp_path):
	from tests.test_loot import BOLTS, KEY, MEDKIT, imported, spot, write_spt

	folder = write_spt(tmp_path / "game")
	path = folder / "locations" / "bigmap" / "looseLoot.json"
	loose = json.loads(path.read_text(encoding="utf-8"))
	loose["spawnpoints"] += [spot((2, 0, 2), 0.3, {KEY: 1, MEDKIT: 3}, name="maybe", always=True), spot((4, 0, 4), 0.2, {BOLTS: 1}, name="maybe", always=True), spot((6, 0, 6), 0.5, {BOLTS: 1}, name="scourge_box")]
	path.write_text(json.dumps(loose), encoding="utf-8")
	old = L.Loot("bigmap", L.read_files(folder, "bigmap"), {})
	versions.use("5.0")
	new = L.Loot("bigmap", L.read_files(folder, "bigmap"), {})
	first, second = new.spot_with_id("(2, 0, 2)", forced=False), new.spot_with_id("(4, 0, 4)", forced=False)
	assert new.chance[[first, second]] == pytest.approx([0.3, 0.2]) and old.chance[[first, second]] == pytest.approx([0.6, 0.4])
	assert [round(share, 2) for _tpl, share, _raid in new.items(first)] == [0.75, 0.25] and len(old.items(first)) == 1  # (one of its items by chance)
	assert old.spot_with_id("(6, 0, 6)", forced=False) is not None and new.spot_with_id("(6, 0, 6)", forced=False) is None  # (an event's)
	assert new.chance[0] < old.chance[0]  # (what is always there takes places of the others)


def test_the_loot_of_another_version_is_not_taken(tmp_path):
	from tests.test_loot import write_spt

	folder = write_spt(tmp_path / "game")
	database(folder / "x", "4.1")  # (only to have the files at hand)
	(folder / "templates").mkdir()
	assert L.loot_database([folder], "bigmap") == folder
	(folder / "templates" / "questVariables.json").write_text("{}", encoding="utf-8")
	assert L.loot_database([folder], "bigmap") is None


# --- the window -------------------------------------------------------------------------------------------

@pytest.fixture
def window(tmp_path):
	from PySide6.QtWidgets import QApplication

	from ui.main_window import MainWindow

	app = QApplication.instance() or QApplication([])
	win = MainWindow(Settings.load(tmp_path / "settings.ini"), GameData(None, "en"))
	yield win
	win.deleteLater()
	app.processEvents()


def answer(monkeypatch, button):
	from PySide6.QtWidgets import QMessageBox

	asked = []
	monkeypatch.setattr(QMessageBox, "question", lambda _parent, _title, text, *_more: asked.append(text) or getattr(QMessageBox.StandardButton, button))
	return asked


def test_the_window_converts_the_open_quests(spt5, window, monkeypatch):
	quest = quest_with({**{k: v for k, v in plant().items() if k != "zoneIds"}, "zoneId": "here"})
	quest["localization"] = {"en": {f"{quest['_id']} name": "Shown", "blank": ""}}
	window.quests.change("Add", lambda data: data.__setitem__(quest["_id"], quest))
	assert window.version_label.text() == "SPT 5.0"
	asked = answer(monkeypatch, "No")
	assert window.convert_quests() is None and "Convert 1 of 1 quests to SPT 5.0" in asked[0] and window.quests.data[quest["_id"]] == quest
	answer(monkeypatch, "Yes")
	window.convert_quests()
	assert window.quests.data[quest["_id"]]["conditions"]["AvailableForFinish"][0]["zoneIds"] == ["here"]
	assert window.locale.data == {f"{quest['_id']} name": "Shown"}
	window.undo()
	assert window.quests.data[quest["_id"]] == quest


def test_another_version_in_the_settings_offers_to_open_the_window_again(window, monkeypatch):
	window.offer_version()
	assert not window.reopen  # (nothing changed: it doesn't ask)
	window.settings.update({"game_version": "5.0"})
	asked = answer(monkeypatch, "No")
	window.offer_version()
	assert "SPT 5.0" in asked[0] and not window.reopen
	answer(monkeypatch, "Yes")
	window.offer_version()
	assert window.reopen


def test_the_settings_window_has_the_versions(window):
	from ui.dialogs import SettingsDialog

	dialog = SettingsDialog(window.settings, window.gamedata)
	combo = dialog.controls["game_version"]
	assert [combo.itemData(i) for i in range(combo.count())] == ["auto", "5.0", "4.1"] and dialog.values()["game_version"] == "auto"
