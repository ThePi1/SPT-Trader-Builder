"""The base game's loot in the Zones tab: its dots in the 3D view (clicking, dragging past one, drawing), the Loot page, and
what your item spawns are checked against. The map and the SPT install are made up (tests/test_loot.py)."""

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
np = pytest.importorskip("numpy")
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow

from core.documents import Document
from maps import geometry as G
from maps import mapdata as M
from maps.triangles import Triangles
from tests.test_loot import BOLTS, CONTAINERS, CRATE, KEY, MEDKIT, QUEST, write_spt
from tests.test_view3d_view import _draw, _move, _signal, view  # noqa: F401 (view is a fixture)
from tests.test_zones_tab import _texts, _write_map
from ui.loot_page import CONTAINERS as CONTAINER_COLOUR
from ui.view3d.view import GAME, LOOT, LootDots, ViewZone
from ui.zones_tab import MY_SPAWN, ZonesTab

MAP = "bigmap"
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


@pytest.fixture(scope="module")
def app():
	return QApplication.instance() or QApplication([])


def _dots(places, spots=None):
	n = len(places)
	return LootDots(np.array(places, float), np.tile([1.0, 0.0, 1.0], (n, 1)), np.full(n, 10.0), np.zeros(n, bool), np.array(spots if spots is not None else range(n)))


# --- the dots in the view ----------------------------------------------------------------------------------

def test_a_click_takes_the_loot_dot_in_sight_before_a_nearer_one_behind_a_wall(view):
	roof = np.array([[[20.1, 3, 10], [20.1, 3, 30], [30, 3, 10]], [[30, 3, 10], [20.1, 3, 30], [30, 3, 30]]], np.float32)
	view.set_walls(Triangles(roof))
	view.camera.distance = 60.0
	view.set_loot(_dots([(20.0, 0, 20), (20.25, 0, 20), (5, 0, 5)], [7, 8, 9]))
	clicked = _signal(view.zone_clicked)
	x, y = view.camera.project((20.25, 0, 20), 800, 600)
	QTest.mouseClick(view, LEFT, NONE, QPoint(round(x), round(y)))
	assert clicked == [(LOOT, 7)]  # (8 is nearer, but under the roof)
	view.set_loot(_dots([(20.25, 0, 20)], [8]))
	QTest.mouseClick(view, LEFT, NONE, QPoint(round(x), round(y)))
	assert clicked[-1] == (LOOT, 8)  # (drawn faintly, and still to be clicked)
	view.set_cut(-1.0)
	assert view.loot_at(x, y, None) is None  # (not drawn above the cut)
	view.set_cut(None)
	view.set_loot(None)
	QTest.mouseClick(view, LEFT, NONE, QPoint(round(x), round(y)))
	assert clicked[-1] is None


def test_a_dot_in_your_zone_is_clicked_but_a_drag_there_moves_the_zone(view):
	box = G.Box((20, 1, 20), (6, 2, 6))
	view.set_zones([(ViewZone("mine", "mine", "visit", box), GAME)])
	view.set_selected("mine", box, "visit", editable=True)
	view.set_loot(_dots([(21, 0, 21)]))
	clicked, edited = _signal(view.zone_clicked), _signal(view.box_edited)
	x, y = view.camera.project((21, 0, 21), 800, 600)
	QTest.mouseClick(view, LEFT, NONE, QPoint(round(x), round(y)))
	assert clicked == [(LOOT, 0)] and not edited
	QTest.mousePress(view, LEFT, NONE, QPoint(round(x), round(y)))
	_move(view, (x + 60, y), LEFT)
	QTest.mouseRelease(view, LEFT, NONE, QPoint(round(x) + 60, round(y)))
	assert edited and edited[0].center[0] > 20.5 and clicked == [(LOOT, 0)]


def test_the_mouse_over_a_dot_says_what_it_is(view):
	view.set_loot(_dots([(20, 0, 20)], [3]))
	view.loot_text = lambda spot: f"spot {spot}"
	x, y = view.camera.project((20, 0, 20), 800, 600)
	view._hover_pos = QPointF(x, y)
	view._hover()
	assert view.hover_loot == 3 and view.hover_point == pytest.approx((20, 0, 20), abs=0.1)
	view._hover_pos = QPointF(x + 80, y)
	view._hover()
	assert view.hover_loot is None


DRAW_LOOT = r'''
import os, sys
os.environ["QT_OPENGL"] = "software"
os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, sys.argv[1])
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication
app = QApplication([])
from maps.navmesh import NavMesh
from maps.triangles import Triangles
from ui.view3d.view import LootDots, MapView
view = MapView()
view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
view.resize(300, 200)
view.set_floor(Triangles.from_navmesh(NavMesh([(0, 0, 0), (40, 0, 0), (40, 0, 40), (0, 0, 40)], [((0, 3, 2, 1), 0)])))
view.set_walls(Triangles(np.array([[[24, 3, 10], [24, 3, 30], [34, 3, 10]], [[34, 3, 10], [24, 3, 30], [34, 3, 30]]], np.float32)))
view.camera.target, view.camera.distance, view.camera.top_down = (21.0, 0.0, 20.0), 14.0, True
places = [(17, 0, 20), (20, 0, 20), (26, 0, 20)]  # a circle, a square, and a circle under a roof
view.set_loot(LootDots(np.array(places, float), np.tile([1.0, 0.0, 1.0], (3, 1)), np.full(3, 20.0), np.array([False, True, False]), np.arange(3)))
view.show()
def done():
	if view.gl_problem:
		print("NOGL", view.gl_problem)
	else:
		image = view.grabFramebuffer()
		at = [view.camera.project((x, 0.1, z), 300, 200) for x, _y, z in places]
		corner = [(round(x) + 8, round(y) + 8) for x, y in at]
		print("PIXELS", *[hex(image.pixel(round(x), round(y))) for x, y in at], *[hex(image.pixel(*c)) for c in corner[:2]], hex(image.pixel(round(at[0][0]), 20)))
	app.quit()
QTimer.singleShot(200, done)
app.exec()
'''


def test_loot_is_drawn_round_or_square_and_faintly_behind_a_roof(tmp_path):
	circle, square, hidden, circle_corner, square_corner, floor = _draw(tmp_path, DRAW_LOOT)
	rgb = lambda p: ((p >> 16) & 0xFF, (p >> 8) & 0xFF, p & 0xFF)
	magenta = lambda p: rgb(p)[0] > 230 and rgb(p)[1] < 25 and rgb(p)[2] > 230
	assert magenta(circle) and magenta(square) and not magenta(hidden)
	assert rgb(hidden)[0] > rgb(hidden)[1] + 40  # (tinted, through the roof)
	assert circle_corner == floor and max(rgb(square_corner)) < 90  # (a circle has no corners; a square's are its dark rim)


# --- the page -----------------------------------------------------------------------------------------------

def _write_containers(maps, containers=CONTAINERS):
	(maps / f"{MAP}{M.CONTAINERS_SUFFIX}").write_text(json.dumps({"format": M.FORMAT, "containers": containers}), encoding="utf-8")


@pytest.fixture
def maps(tmp_path):
	"""A maps folder with one map, imported from a game with a made-up SPT install in it."""
	write_spt(tmp_path / "game")
	folder = tmp_path / "maps"
	folder.mkdir()
	_write_map(folder, source=tmp_path / "game")
	_write_containers(folder)
	return folder


@pytest.fixture
def tab(app, maps):
	window = QMainWindow()
	tab = ZonesTab(maps_folder=maps)
	window.setCentralWidget(tab)
	tab.load()
	yield tab
	window.deleteLater()


def _rows(table):
	return [tuple(table.topLevelItem(i).text(c) for c in range(table.columnCount())) for i in range(table.topLevelItemCount())]


def _open(tab):
	tab.editTabs.setCurrentWidget(tab.lootPage)
	return tab.loot_page.loot()


def test_the_loot_is_read_and_drawn_once_its_page_is_opened(tab, maps):
	assert tab.view.loot is None and not tab.lootBox.isChecked() and not (maps / f"{MAP}.loot.npz").exists()
	loot = _open(tab)
	assert tab.lootBox.isChecked() and len(tab.view.loot.at) == 14 == len(loot.dots_at)
	assert tab.checksList.isHidden() and "Select a dot" in tab.hintLabel.text()  # (the page takes the checks' room)
	assert "Showing 6 loose loot spawns (4 avg.)" in tab.lootSummaryLabel.text() and "4 containers, 3 quest item spots" in tab.lootSummaryLabel.text()
	assert tab.lootSpotsList.isHidden() and not tab.lootCopyButton.isEnabled()
	tab.lootLooseBox.setChecked(False)
	assert sorted(tab.view.loot.spot.tolist()) == list(range(6, 13)) and tab.view.loot.square.sum() == 4
	assert tab.view.loot.colour[tab.view.loot.square][0].tolist() == pytest.approx(CONTAINER_COLOUR)
	tab.lootBox.setChecked(False)
	assert tab.view.loot is None and "Enable loot above the map" in tab.lootSummaryLabel.text()
	tab.editTabs.setCurrentWidget(tab.zonesPage)
	assert not tab.checksList.isHidden()


def test_clicking_a_spot_lists_what_it_can_have(tab):
	loot = _open(tab)
	tab.view.zone_clicked.emit((LOOT, 0))
	assert tab.loot_page.spot == 0 and tab.view.loot_picked == [(5, 0, 5)] and tab.view.loot_label == "Loose loot"
	assert tab.lootSpotLabel.text().startswith("<b>Loose loot</b> at 5.0, 0.0, 5.0 (Yard)") and "2 in spawn pool" in tab.lootSpotLabel.text()
	assert [(name, there) for name, there, _raid in _rows(tab.lootItemsList)] == [(MEDKIT, "75%"), (BOLTS, "25%")]  # (no game data here to name them)
	assert tab.loot_page.about(0).startswith("Loose loot: ") and tab.loot_page.about(0).endswith(" of raids") and tab.loot_page.about(6) == f"Quest item: {QUEST}"
	tab.select((LOOT, 2))
	assert len(tab.view.loot_picked) == 2 and "at one of 2 places" in tab.lootSpotLabel.text()
	tab.select((LOOT, 4))
	assert "This item spawns at one of 2 locations (75% to spawn here)" in tab.lootSpotLabel.text()
	tab.select((LOOT, 9))
	assert "100% chance to spawn (1.5 items on average)" in tab.lootSpotLabel.text() and not tab.lootCopyButton.isEnabled()
	assert _rows(tab.lootItemsList)[0] == (KEY, "100%", "100%") and tab.view.loot_label == CRATE
	tab.select(("base", 0))  # (a zone instead)
	assert tab.loot_page.spot is None and tab.view.loot_picked == [] and tab.editTabs.currentWidget() is tab.zonesPage
	assert len(tab.view.loot.at) == len(loot.dots_at)  # (the loot stays shown)


def test_searching_for_an_item_leaves_the_spots_that_can_have_it_the_likeliest_first(tab):
	loot = _open(tab)
	tab.lootSearch.setText(KEY[:8])
	tab.lootSearch.returnPressed.emit()
	assert tab.loot_page.item == KEY and tab.lootSearch.text() == KEY
	assert sorted(tab.view.loot.spot.tolist()) == [4, 5, 9]
	assert _rows(tab.lootSpotsList) == [(f"{CRATE}, Yard", "100%"), ("Loose loot, Yard", "75%"), ("Loose loot, Yard", "25%")] and not tab.lootSpotsList.isHidden()
	assert "3 spawns, 2.0 average per raid" in tab.lootSummaryLabel.text()
	tab.lootSpotsList.itemClicked.emit(tab.lootSpotsList.topLevelItem(1), 0)
	assert tab.loot_page.spot == 4 and tab.lootItemsList.currentItem().text(0) == KEY and KEY in tab.loot_page.about(4)
	tab.select((LOOT, 9))
	row = next(tab.lootItemsList.topLevelItem(i) for i in range(tab.lootItemsList.topLevelItemCount()) if tab.lootItemsList.topLevelItem(i).text(0) == BOLTS)
	tab.lootItemsList.itemDoubleClicked.emit(row, 0)  # (where else that one spawns)
	assert tab.loot_page.item == BOLTS and "(SPT allows 1 at most)" in tab.lootSummaryLabel.text() and loot.limit(BOLTS) == 1
	tab.loot_page.find("5")  # (in every name)
	assert "Showing 5 items." in tab.statusLabel.text() and tab.loot_page.item == BOLTS
	tab.loot_page.find("no such thing")
	assert 'No loot "no such thing" found on this map' in tab.statusLabel.text()
	tab.lootSearch.setText("")
	assert tab.loot_page.item is None and len(tab.view.loot.at) == 14


def test_a_spot_is_copied_as_the_start_of_a_spawn_of_your_own(tab):
	_open(tab)
	tab.select((LOOT, 0))
	tab.lootItemsList.setCurrentItem(tab.lootItemsList.topLevelItem(1))
	record = tab.loot_page.copy()
	template = record["template"]
	assert template["Items"][0]["_tpl"] == BOLTS and template["Position"] == {"x": 5, "y": 0, "z": 5} and template["Rotation"] == {"x": 0, "y": 90, "z": 0}
	assert template["useGravity"] and tab.selected == (MY_SPAWN, MAP, 0) and tab.editTabs.currentWidget() is tab.spawnsPage
	assert tab.spawn_doc.undo_label == "Copy loot spot"
	tab.select((LOOT, 9))
	assert tab.loot_page.copy() is None and len(tab.spawn_doc.data[MAP]) == 1  # (what is in a container is no spot for an item)


def test_your_spawns_are_checked_against_the_games_own_and_told_how_often_they_come(tab, tmp_path):
	_open(tab)
	tab.select((LOOT, 6))
	tab.loot_page.copy()  # (a quest item's place, into a forced file)
	errors = [text for text in _texts(tab.checksList) if text.startswith("Error")]
	assert len(errors) == 1 and "WTT will keep the base game's spawn and ignore this one" in errors[0] and "locationId (7, 0, 7)." in errors[0]
	tab.spawnXSpin.setValue(7.5)
	assert not [text for text in _texts(tab.checksList) if text.startswith("Error")]
	tab.set_spawn_document(Document({}, tmp_path / "CustomSpawnpoints" / "loot.json"))
	tab.select((LOOT, 0))
	tab.loot_page.copy()
	tab.spawnAlwaysBox.setChecked(False)
	tab.spawnChanceSpin.setValue(0.5)
	texts = _texts(tab.checksList)
	assert any(text.startswith("Warning: The base game has a loose loot spot on this map with locationId (5, 0, 5)") for text in texts)
	assert any(text.startswith("Note: Spawns in ") and "out of 6 spots per raid" in text for text in texts)


def test_the_pages_lists_take_its_spare_height_not_its_labels(app, maps):
	"""(A wrapped label takes spare height when nothing else asks for it; the Zones page's file label did once.)"""
	window = QMainWindow()
	tab = ZonesTab(maps_folder=maps)
	window.setCentralWidget(tab)
	window.resize(1500, 950)
	window.show()
	tab.load()
	_open(tab)
	tab.loot_page.set_item(KEY)
	tab.select((LOOT, 4))
	for _ in range(5):
		app.processEvents()
	for label in (tab.lootSummaryLabel, tab.lootSpotLabel):
		assert label.height() <= label.heightForWidth(label.width()) + 2, label.objectName()
	assert min(tab.lootSpotsList.height(), tab.lootItemsList.height()) > 200
	tab.editTabs.setCurrentWidget(tab.spawnsPage)
	for _ in range(5):
		app.processEvents()
	assert tab.editTabs.height() <= tab.editTabs.sizeHint().height() and tab.spawnFileLabel.height() <= tab.spawnFileLabel.heightForWidth(tab.spawnFileLabel.width()) + 2
	window.close()
	window.deleteLater()


def test_the_page_says_what_is_missing(app, maps, tmp_path):
	window = QMainWindow()
	(maps / f"{MAP}{M.CONTAINERS_SUFFIX}").unlink()
	tab = ZonesTab(maps_folder=maps)
	window.setCentralWidget(tab)
	tab.load()
	_open(tab)
	assert "Containers are missing" in tab.lootSummaryLabel.text() and len(tab.view.loot.at) == 10
	_write_containers(maps)
	tab.load()  # (as after importing the maps again)
	assert "Containers are missing" not in tab.lootSummaryLabel.text() and len(tab.view.loot.at) == 14
	(tmp_path / "game" / "SPT_Runtime" / "SPT_Data" / "database" / "locations" / MAP / "looseLoot.json").unlink()
	tab.loot_page.forget()
	assert tab.view.loot is None and "Select your SPT_Data/database folder in Settings" in tab.lootSummaryLabel.text()
	window.deleteLater()


def test_the_loot_multipliers_in_the_settings_are_used_and_said(app, maps):
	from core.settings import Settings

	window = QMainWindow()
	tab = ZonesTab(Settings({"container_loot_multipliers": "bigmap=2, woods=3"}), maps_folder=maps)
	window.setCentralWidget(tab)
	tab.load()
	loot = _open(tab)
	assert loot.container_multiplier == 2.0 and loot.overrides == {"containers": 2.0}
	assert "Using loot multiplier overrides: containers 2." in tab.lootSummaryLabel.text()
	assert tab.loot_multipliers()[1] == {MAP: (0.75, 1.0)}  # (SPT's own, for Settings > Loot)
	window.deleteLater()
