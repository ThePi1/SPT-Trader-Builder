"""WTT-CommonLib's quest side and date files and quest images from the command line: a spec's "onlyFor" and "dates"
written to QuestSideData.json / QuestTimeData.json, read back by `quest show`, flagged by `check`, written by `package`
with the quests' images, and found by `project init`."""

import json

import pytest

from cli import spec as S
from cli.workspace import Workspace
from tests.test_cli import PRAPOR, SUPPLY_RUN, plain_program, run  # noqa: F401 (a fixture)
from tests.test_projects import TRADER, mod  # noqa: F401 (a fixture)

CHRISTMAS = {"StartMonth": 12, "StartDay": 20, "EndMonth": 1, "EndDay": 5}


@pytest.fixture
def project(tmp_path):
	path = tmp_path / "project.json"
	path.write_text(json.dumps({
		"quests": "quests.json", "locale": "en.json", "assort": "assort.json", "questassort": "questassort.json", "trader": "Prapor",
		"questside": "db/CustomQuests/QuestSideData.json", "questtime": "db/CustomQuests/QuestTimeData.json", "images": "images",
	}), encoding="utf-8")
	return path


def _read(path):
	return json.loads(path.read_text(encoding="utf-8"))


def _spec(tmp_path, **keys):
	path = tmp_path / "spec.json"
	path.write_text(json.dumps(dict(SUPPLY_RUN, **keys)), encoding="utf-8")
	return path


def test_a_quest_is_made_faction_only_and_dated_and_shown_so(project, capsys, tmp_path):
	code, added = run(capsys, "--project", project, "quest", "add", _spec(tmp_path, onlyFor="USEC", dates=CHRISTMAS), "--write")
	quest_id = added["quests"][0]["id"]
	side, dates = tmp_path / "db" / "CustomQuests" / "QuestSideData.json", tmp_path / "db" / "CustomQuests" / "QuestTimeData.json"
	assert code == 0 and _read(side) == {"usecOnlyQuests": [quest_id], "bearOnlyQuests": []} and _read(dates) == {quest_id: CHRISTMAS}
	assert "onlyFor" not in _read(tmp_path / "quests.json")[quest_id]  # (WTT's files say it, not the quest)
	code, shown = run(capsys, "--project", project, "quest", "show", quest_id, "--out", tmp_path / "q.json")
	spec = _read(tmp_path / "q.json")
	assert spec["onlyFor"] == "usec" and spec["dates"] == CHRISTMAS
	spec["onlyFor"] = "bear"
	del spec["dates"]
	(tmp_path / "q.json").write_text(json.dumps(spec), encoding="utf-8")
	code, _updated = run(capsys, "--project", project, "quest", "update", tmp_path / "q.json", "--write")
	assert code == 0 and _read(side) == {"usecOnlyQuests": [], "bearOnlyQuests": [quest_id]} and _read(dates) == {}
	code, removed = run(capsys, "--project", project, "quest", "remove", quest_id, "--write")
	assert code == 0 and removed["side_and_dates"] == {"onlyFor": "bear"} and _read(side)["bearOnlyQuests"] == []


def test_a_shown_quest_with_side_and_dates_builds_again_unchanged(project, capsys, tmp_path):
	_code, added = run(capsys, "--project", project, "quest", "add", _spec(tmp_path, onlyFor="bear", dates=CHRISTMAS), "--write")
	ws = Workspace(project)
	quest = ws.quests.data[added["quests"][0]["id"]]
	spec = json.loads(json.dumps(S.describe_quest(quest, ws)))
	assert spec["onlyFor"] == "bear"
	built, _texts, _locks = S.build_quest(spec, ws, S.Resolver(ws), quest["_id"])
	assert built == quest


def test_bad_sides_and_dates_in_a_spec_are_problems(project, capsys, tmp_path):
	code, failed = run(capsys, "--project", project, "quest", "add", _spec(tmp_path, onlyFor="scav", dates={"StartMonth": 13, "StartDay": 1, "EndMonth": 2, "EndDay": 29}))
	text = "\n".join(failed["problems"])
	assert code == 1 and "onlyFor" in text and "isn't a month" in text and "29 February" in text
	config = _read(project)
	del config["questside"]
	project.write_text(json.dumps(config), encoding="utf-8")
	code, failed = run(capsys, "--project", project, "quest", "add", _spec(tmp_path, onlyFor="usec"))
	assert code == 1 and "questside" in failed["problems"][0]


def test_check_flags_bad_side_and_date_files(project, capsys, tmp_path):
	_code, added = run(capsys, "--project", project, "quest", "add", _spec(tmp_path, side="Bear"), "--write")
	quest_id = added["quests"][0]["id"]
	folder = tmp_path / "db" / "CustomQuests"
	folder.mkdir(parents=True)
	(folder / "QuestSideData.json").write_text(json.dumps({"usecOnlyQuests": [quest_id, "not an id"]}), encoding="utf-8")
	(folder / "QuestTimeData.json").write_text(json.dumps({quest_id: {"StartMonth": 4, "StartDay": 31, "EndMonth": 5, "endDay": 1}}), encoding="utf-8")
	code, checked = run(capsys, "--project", project, "check")
	found = {(p["level"], p["message"].split(":")[0].split(" (")[0]) for p in checked["problems"] if p["file"].startswith("Quest")}
	assert code == 0 and ("error", "is missing") in found  # (no bearOnlyQuests: WTT reads none of it)
	assert ("warning", "'not an id' isn't a valid id") in found
	assert ("warning", "Supply run is only for USECs here, but its side is Bear") in found
	assert ("error", "StartDay 31 isn't a day of month 4") in found and ("error", "endDay isn't read") in found
	assert ("error", "EndDay must be a whole number") in found


def test_package_writes_the_side_and_date_files_and_copies_the_images(project, capsys, tmp_path):
	icon = "/files/quest/icon/supply_run.png"
	run(capsys, "--project", project, "quest", "add", _spec(tmp_path, onlyFor="usec", dates=CHRISTMAS, image=icon), "--write")
	code, checked = run(capsys, "--project", project, "check")
	assert any("supply_run isn't the base game's" in p["message"] for p in checked["problems"])
	(tmp_path / "images").mkdir()
	(tmp_path / "images" / "supply_run.png").write_bytes(b"\x89PNG picture")
	code, checked = run(capsys, "--project", project, "check")
	assert not any("supply_run" in p["message"] for p in checked["problems"])
	out_dir = tmp_path / "mod"
	code, result = run(capsys, "--project", project, "package", "--out", out_dir, "--write")
	base = out_dir / "db" / "CustomQuests"
	assert code == 0 and (base / PRAPOR / "Images" / "supply_run.png").read_bytes() == b"\x89PNG picture"
	assert _read(base / "QuestSideData.json")["usecOnlyQuests"] and list(_read(base / "QuestTimeData.json").values()) == [CHRISTMAS]


def test_project_init_names_the_side_and_date_files_and_the_images(mod, capsys):
	(mod / "db" / "CustomQuests" / TRADER / "Images").mkdir()
	code, result = run(capsys, "project", "init", "--mod", mod, "--out", mod / "projects")
	config = next(p["config"] for p in result["projects"] if p["file"].endswith("project.courier.json"))
	assert code == 0 and config["questside"] == "../db/CustomQuests/QuestSideData.json" and config["questtime"] == "../db/CustomQuests/QuestTimeData.json"
	assert config["images"] == f"../db/CustomQuests/{TRADER}/Images"
