"""Settings > Loot: a map's loot multipliers where they differ from SPT's files (core.settings, ui.dialogs.LootMultipliers),
and maps.loot working the chances out with them. The Loot page's use of them is in test_loot_page.py."""

import pytest

from core import settings as S
from core.settings import Settings, SettingsError

np = pytest.importorskip("numpy")

from maps import loot as L
from tests.test_loot import imported, write_spt


def test_multipliers_are_lists_of_map_and_number():
	assert S.parse_multipliers("") == {} and S.parse_multipliers(" bigmap = 3, Woods=2.5 ,") == {"bigmap": 3.0, "woods": 2.5}
	assert S.format_multipliers({"woods": 2.5, "bigmap": 3.0}) == "bigmap=3, woods=2.5"
	for odd in ("bigmap", "big map=2", "bigmap=x", "bigmap=-1", "bigmap=101", "bigmap=nan"):
		with pytest.raises(ValueError):
			S.parse_multipliers(odd)
	assert S.validate({"loose_loot_multipliers": "bigmap=x"}) == {"loose_loot_multipliers": "bigmap: must be a number from 0 to 100."}
	assert S.validate({"container_loot_multipliers": "bigmap=2, woods=0"}) == {}
	assert S.map_multipliers(Settings({"loose_loot_multipliers": "bigmap=3"}), "loose_loot_multipliers") == {"bigmap": 3.0}
	assert S.map_multipliers(Settings({"loose_loot_multipliers": "odd"}), "loose_loot_multipliers") == {} == S.map_multipliers(None, "loose_loot_multipliers")


def test_they_are_kept_in_the_settings_file(tmp_path):
	path = tmp_path / "settings.ini"
	path.write_text("[loot]\nloose_loot_multipliers = Woods=2.5,bigmap=3\n", encoding="utf-8")
	assert (Settings.load(path).loose_loot_multipliers, Settings.load(path).container_loot_multipliers) == ("bigmap=3, woods=2.5", "")
	assert Settings().loose_loot_multipliers == "" == Settings().container_loot_multipliers  # (none: SPT's own)
	path.write_text("[loot]\ncontainer_loot_multipliers = bigmap=lots\n", encoding="utf-8")
	with pytest.raises(SettingsError):
		Settings.load(path)


def test_a_maps_multipliers_change_its_chances_without_reading_spts_files_again(tmp_path, monkeypatch):
	database = write_spt(tmp_path / "game")
	assert L.default_multipliers(database) == {"bigmap": (0.75, 1.0)} and L.default_multipliers(tmp_path) == {} == L.default_multipliers(None)
	mapdata = imported(tmp_path / "maps")
	files = L.load(mapdata, database)
	assert (files.loose_multiplier, files.container_multiplier, files.overrides) == (0.75, 1.0, {})
	monkeypatch.setattr(L, "read_files", lambda *a: pytest.fail("read again"))  # (the copy kept beside the map does)
	more = L.load(mapdata, database, loose_multiplier=1.5, container_multiplier=2)
	none = L.load(mapdata, database, loose_multiplier=0, container_multiplier=0)
	assert more.overrides == {"loose": 1.5, "containers": 2} and none.overrides == {"loose": 0, "containers": 0}
	# 4 spots a raid times the multiplier, the one of probability 1 first: 2 of the 3 drawn from, all 3, none
	assert files.used == pytest.approx(4.0) and more.used == pytest.approx(5.0, abs=0.01) and none.used == pytest.approx(2.0)
	assert (files.holds(9), more.holds(9), none.holds(9)) == pytest.approx((1.5, 3.0, 0.0))  # (0 or 2 items in a crate, times it)
	assert dict((tpl, odds) for tpl, odds, _raid in none.items(10)) == {}
	assert files.chance[9:].tolist() == more.chance[9:].tolist()  # (which containers there are doesn't change)


pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QLabel

from ui.dialogs import SettingsDialog


@pytest.fixture(scope="module")
def app():
	return QApplication.instance() or QApplication([])


MAPS, SPT = {"bigmap": "Customs", "Woods": "Woods"}, {"bigmap": (2.5, 1.0), "woods": (1.9, 1.0)}


def test_the_loot_tab_lists_the_maps_with_spts_values_in_grey(app, tmp_path):
	path = tmp_path / "settings.ini"
	path.write_text("[loot]\nloose_loot_multipliers = bigmap=3, develop=9\n", encoding="utf-8")
	settings = Settings.load(path)
	dialog = SettingsDialog(settings, None, loot=(MAPS, SPT))
	tab, boxes = dialog.loot, dialog.loot.boxes
	assert dialog.tabs.tabText(dialog.tabs.indexOf(tab)) == "Loot" and dialog.tabs.tabText(dialog.tabs.count() - 1) == "Updates"
	assert [tab.table.item(row, 0).text() for row in range(tab.table.rowCount())] == ["Customs", "Woods"]
	assert boxes[("bigmap", "loose_loot_multipliers")].text() == "3" and boxes[("woods", "loose_loot_multipliers")].text() == ""
	assert boxes[("woods", "loose_loot_multipliers")].placeholderText() == "1.9" and boxes[("woods", "container_loot_multipliers")].placeholderText() == "1"
	boxes[("woods", "container_loot_multipliers")].setText("1.50")
	boxes[("bigmap", "loose_loot_multipliers")].clear()
	dialog.accept()
	assert (settings.loose_loot_multipliers, settings.container_loot_multipliers) == ("develop=9", "woods=1.5")  # (a map not listed is kept)
	assert Settings.load(path).container_loot_multipliers == "woods=1.5"
	again = SettingsDialog(settings, None, loot=(MAPS, SPT))
	assert again.loot.boxes[("woods", "container_loot_multipliers")].text() == "1.5"
	next(b for b in again.loot.findChildren(type(again.buttons.buttons()[0])) if b.text() == "Use SPT's values").click()
	assert again.loot.values() == {"loose_loot_multipliers": "develop=9", "container_loot_multipliers": ""}


def test_without_spts_files_the_values_are_unknown_and_a_bad_one_isnt_saved(app, tmp_path, monkeypatch):
	settings = Settings(path=tmp_path / "settings.ini")
	dialog = SettingsDialog(settings, None, loot=({"bigmap": "Customs"}, {}))
	assert dialog.loot.boxes[("bigmap", "loose_loot_multipliers")].placeholderText() == "?"
	assert "aren't known" in dialog.loot.findChild(QLabel).text()
	told = []
	monkeypatch.setattr("ui.dialogs.QMessageBox.warning", lambda *a: told.append(a[2]))
	dialog.loot.boxes[("bigmap", "loose_loot_multipliers")].setText("200")  # (the box lets it be typed; saving says no)
	dialog.accept()
	assert told and "from 0 to 100" in told[0] and settings.loose_loot_multipliers == ""
	assert [dialog.loot.table.item(0, 0).text()] == ["Customs"] and SettingsDialog(settings, None).loot.table.rowCount() == 0


def test_the_window_shows_every_tabs_name_and_room_for_the_table(app):
	dialog = SettingsDialog(Settings(), None, loot=(MAPS, SPT))
	dialog.show()
	app.processEvents()
	bar = dialog.tabs.tabBar()
	assert all(bar.tabRect(i).right() <= bar.width() for i in range(bar.count())) and dialog.height() >= 480
	dialog.close()
