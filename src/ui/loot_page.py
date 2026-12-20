"""The Loot page of the Zones tab: the base game's loot on the 3D view (maps.loot), to look at.

Every loot spot of the map is a dot (ui.view3d.view.LootDots): loose loot, the containers and the quest items. Clicking
one lists what it can have, with the chance of each in a raid; searching for an item leaves only the spots that can
have it, coloured by how likely that is, with the likeliest listed. A loose or quest item spot can be copied into your
item spawn file as the start of a spawn of your own.

The widgets are in ui/designer/zones_tab.ui (lootPage, and lootBox in the Show row); this class fills them and is told
by the tab when the map changes or a dot is clicked. A map's loot is read when it is first needed: for this page, or for
the checks of your spawns (clashes with the game's own, and how often one that comes by chance does).
"""

import html
import logging

import numpy as np
from PySide6.QtCore import QObject, QStringListModel, Qt
from PySide6.QtWidgets import QCompleter, QSizePolicy, QTreeWidgetItem

from core.settings import map_multipliers
from maps import geometry as G
from maps import loot as L
from maps import spawns as S
from ui.view3d.view import LOOT, LootDots

log = logging.getLogger(__name__)

RARE, OFTEN = np.array([0.35, 0.60, 1.0]), np.array([1.0, 0.90, 0.15])  # the colours of a spot rarely and often used
CONTAINERS, QUESTS = (1.0, 0.55, 0.1), (1.0, 0.25, 0.75)
DOT = 10.0  # pixels: a dot's width
BEST = 200  # the most spots listed for an item
ROOM = (12.0, 5.0, 12.0)  # metres round a spot to bring into view
HINT = "Select a dot to view what can spawn there.\nCircles - loose loot, Squares - containers, Pink circles - quest items."
NO_LOOT = (
	"No loot found (loot comes from the SPT database). Select your SPT_Data/database folder in Settings or import the maps "
	"from your SPT game folder."
)


def _mix(amount):
	"""The colours from RARE (0) to OFTEN (1)."""
	amount = np.clip(amount, 0.0, 1.0)[:, None]
	return (1.0 - amount) * RARE + amount * OFTEN


class LootPage(QObject):
	def __init__(self, tab):
		super().__init__(tab)
		self.tab = tab
		self.item = None  # the item searched for (its template id)
		self.spot = None  # the number of the spot being looked at
		self._loots = {}  # {location: its maps.loot.Loot, or None when there is none to read}
		self._names = {}  # {an item's name as the search lists it: its template id} of this map's loot
		self._drawn = None  # the location whose dots are in the view
		self._words = QStringListModel(self)
		completer = QCompleter(self._words, self)
		completer.setFilterMode(Qt.MatchFlag.MatchContains)
		completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
		completer.setMaxVisibleItems(14)
		completer.activated.connect(self.find)
		t = tab
		t.lootSearch.setCompleter(completer)
		t.lootSearch.returnPressed.connect(lambda: self.find(t.lootSearch.text()))
		t.lootSearch.textChanged.connect(lambda text: None if text.strip() else self.set_item(None))
		t.lootBox.toggled.connect(lambda _on: self.refresh())
		for box in (t.lootLooseBox, t.lootContainersBox, t.lootQuestBox):
			box.toggled.connect(lambda _on: self.refresh())
		t.lootSpotsList.itemClicked.connect(lambda row, _c: self.pick(row.data(0, Qt.ItemDataRole.UserRole), look=True))
		t.lootItemsList.itemDoubleClicked.connect(lambda row, _c: self.set_item(row.data(0, Qt.ItemDataRole.UserRole)))
		t.lootItemsList.currentItemChanged.connect(lambda _now, _was: self._fill_buttons())
		t.lootCopyButton.clicked.connect(lambda _c=False: self.copy())
		t.lootLookButton.clicked.connect(lambda _c=False: self.look())
		t.lootSummaryLabel.linkActivated.connect(lambda _link: t.import_maps(t._game_dir()))
		t.view.loot_text = self.about
		self.refresh()

	# --- reading it -----------------------------------------------------------------------------------------
	def loot(self, location=None):
		"""The loot of the map shown (or of this one), read now if it hasn't been; None when there is none to read."""
		t = self.tab
		location = location or t.location
		if location in self._loots:
			return self._loots[location]
		if location is None or t.index is None or location not in t.index.game_maps:
			return None
		self._loots[location] = None
		database = L.loot_database(t.loot_databases(), location)
		if database is None:
			return None
		was, t._loading = t._loading, True  # (the panel lets the window paint meanwhile: see ZonesTab._read_map)
		t.loadingPanel.start(f"Reading loot for {t.map_names.get(location, location)}")
		try:
			mine = lambda key: map_multipliers(t.settings, key).get(location.lower())  # (Settings > Loot)
			self._loots[location] = L.load(
				t.index.map(location), database, t.loadingPanel.say,
				loose_multiplier=mine("loose_loot_multipliers"), container_multiplier=mine("container_loot_multipliers"),
			)
		except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:  # (files of another shape: an SPT version this doesn't know, a mod's)
			log.exception("Couldn't read the loot")
			t.statusLabel.setText(f"Loot could not be read for this map ({database}, {e})")
		finally:
			t._loading = was
			t.loadingPanel.finish()
		return self._loots[location]

	def forget(self):
		"""Read the loot again when it is next needed (the maps were imported again, or another SPT database chosen)."""
		self._loots.clear()
		self.map_changed()

	# --- what is shown ----------------------------------------------------------------------------------------
	def is_open(self):
		return self.tab.editTabs.currentWidget() is self.tab.lootPage

	def page_changed(self):
		"""The right panel shows another page: this one has no use for the checks, and takes their room."""
		t, here = self.tab, self.is_open()
		t.checksLabel.setVisible(not here)
		t.checksList.setVisible(not here)
		policy = t.editTabs.sizePolicy()
		policy.setVerticalPolicy(QSizePolicy.Policy.Expanding if here else QSizePolicy.Policy.Maximum)
		t.editTabs.setSizePolicy(policy)
		if here:
			t.lootBox.setChecked(True)

	def map_changed(self):
		self.spot = None
		self.refresh()

	def names_changed(self):
		"""What items are called may have changed (the reference files did)."""
		self._drawn = None
		self.refresh()

	def refresh(self):
		"""Draw the map's loot (when it is shown), and fill the page."""
		t = self.tab
		loot = self.loot() if t.lootBox.isChecked() else None
		if loot is not None and self._drawn != loot.location:
			self._name_items(loot)
		self._drawn = loot.location if loot is not None else None
		if loot is None:
			self.spot = None
			t.view.set_loot(None)
			t.lootSummaryLabel.setText(NO_LOOT if t.lootBox.isChecked() and t.location is not None else "(Enable loot above the map to view)")
			t.lootSpotsList.setVisible(False)
		else:
			self._draw(loot)
		self._show_spot()

	def _name_items(self, loot):
		self._names = {}
		for tpl in loot.tpls:
			name = self.tab.item_name(tpl).strip()
			self._names[f"{name} ({tpl})" if name in self._names else name] = tpl
		self._words.setStringList(sorted(self._names, key=str.lower))

	def _draw(self, loot):
		t = self.tab
		shown = np.zeros(len(loot), bool)
		for kind, box in ((L.LOOSE, t.lootLooseBox), (L.CONTAINER, t.lootContainersBox), (L.PLACED, t.lootQuestBox)):
			shown |= (loot.kind == kind) & box.isChecked()
		shown[:loot.loose] &= np.diff(loot.a["loose_ends"]) > 0  # (a few have nothing left outside the seasonal events)
		chances = loot.chances(self.item) if self.item else loot.chance
		if self.item:
			shown &= chances > 0
		on = np.flatnonzero(shown[loot.dots_spot])
		spot = loot.dots_spot[on]
		kind, value = loot.kind[spot], chances[spot] * loot.dots_share[on]
		size = np.full(len(on), DOT)
		if self.item:
			top = np.percentile(value, 98) if len(value) else 1.0
			colour = _mix(value / max(top, 1e-12))
			size = DOT * (0.75 + 0.7 * np.clip(value / max(top, 1e-12), 0.0, 1.0))
		else:
			colour = _mix(value)
			colour[kind == L.CONTAINER] = CONTAINERS
			colour[kind == L.PLACED] = QUESTS
		order = np.argsort(value, kind="stable")  # (the likelier over the others)
		t.view.set_loot(LootDots(loot.dots_at[on][order], colour[order], size[order], (kind == L.CONTAINER)[order], spot[order]))
		if self.spot is not None and not shown[self.spot]:
			self.spot = None
		self._summary(loot, np.flatnonzero(shown), chances)

	def _summary(self, loot, spots, chances):
		t = self.tab
		lines = []
		t.lootSpotsList.clear()
		t.lootSpotsList.setVisible(bool(self.item) and len(spots) > 0)
		if not self.item:
			lines.append(
				f"Showing {loot.loose:,} loose loot spawns ({loot.used:,.0f} avg.), "
				f"{int((loot.kind == L.CONTAINER).sum()):,} containers, {loot.placed:,} quest item spots."
			)
		elif not len(spots):
			lines.append(f"{html.escape(t.item_name(self.item))} not found in any loot spawn on this map.")
		else:
			most = loot.limit(self.item)
			lines.append(
				f"<b>{html.escape(t.item_name(self.item))}</b>: {len(spots):,} spawn{'' if len(spots) == 1 else 's'}, "
				f"{_count(loot.expected(self.item))} average per raid{f' (SPT allows {most} at most)' if most is not None else ''}."
			)
			for spot in spots[np.argsort(-chances[spots], kind="stable")][:BEST].tolist():
				area = self.area(loot, spot)
				row = QTreeWidgetItem([self.title(loot, spot) + (f", {area}" if area else ""), L.percent(chances[spot])])
				row.setData(0, Qt.ItemDataRole.UserRole, spot)
				row.setToolTip(0, ", ".join(f"{v:.1f}" for v in loot.at[spot]))
				row.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
				t.lootSpotsList.addTopLevelItem(row)
			_fit(t.lootSpotsList)
		if loot.overrides:
			named = {"loose": "loose loot", "containers": "containers"}
			lines.append("Using loot multiplier overrides: " + ", ".join(f"{named[k]} {v:g}" for k, v in loot.overrides.items()) + ".")
		if not loot.has_places:
			lines.append("Containers are missing due to old map imports. <a href=\"import\">Reimport maps</a>.")
		t.lootSummaryLabel.setText("<br>".join(lines))

	def title(self, loot, spot):
		kind = int(loot.kind[spot])
		return self.tab.item_name(loot.container_type(spot)) if kind == L.CONTAINER else L.KIND_NAME[kind]

	def area(self, loot, spot):
		"""The part of the map a spot is in (the smallest of the map's areas around it: they are named after the game's
		scenes), or ""."""
		x, y, z = (float(v) for v in loot.at[spot])
		around = [
			((a["max"][0] - a["min"][0]) * (a["max"][2] - a["min"][2]), a["name"]) for a in self.tab.index.map(loot.location).areas
			if a["min"][0] <= x <= a["max"][0] and a["min"][2] <= z <= a["max"][2]
		]
		return min(around)[1].removesuffix("_indoor").removesuffix("_Indoor").replace("_", " ") if around else ""

	def about(self, spot):
		"""A line about a spot, for the view to say while the mouse is over it."""
		loot = self.loot()
		if loot is None or not 0 <= spot < len(loot):
			return ""
		if self.item:
			return f"{self.title(loot, spot)}: {self.tab.item_name(self.item)} in {L.percent(loot.chances(self.item)[spot])} of raids"
		if loot.kind[spot] == L.PLACED:
			return f"Quest item: {self.tab.item_name(loot.items(spot)[0][0])}"
		return f"{self.title(loot, spot)}: {L.percent(loot.chance[spot])} of raids"

	# --- looking for an item ------------------------------------------------------------------------------------
	def find(self, text):
		"""Show where the item with this name (or the only one with these words in its name) spawns."""
		t = self.tab
		words = text.lower().split()
		if not words:
			self.set_item(None)
			return
		t.lootBox.setChecked(True)
		exact = [tpl for name, tpl in self._names.items() if name.lower() == text.strip().lower()]
		found = exact or [tpl for name, tpl in self._names.items() if all(w in name.lower() for w in words)]
		if len(found) == 1:
			self.set_item(found[0])
		else:
			t.statusLabel.setText(
				f"Showing {len(found)} items." if found
				else f'No loot "{text.strip()}" found on this map.'
			)

	def set_item(self, tpl):
		"""Show only the spots that can have this item (None: every spot)."""
		t = self.tab
		name = next((n for n, i in self._names.items() if i == tpl), t.item_name(tpl)) if tpl else ""
		if t.lootSearch.text() != name and (tpl or t.lootSearch.text().strip()):
			t.lootSearch.blockSignals(True)
			t.lootSearch.setText(name)
			t.lootSearch.setCursorPosition(0)
			t.lootSearch.blockSignals(False)
		if tpl == self.item:
			return
		self.item = tpl
		self.refresh()

	# --- a spot --------------------------------------------------------------------------------------------------
	def pick(self, spot, look=False):
		"""Look at this spot (None: at none): ring it in the view and list what it can have."""
		self.spot = spot
		self._show_spot()
		if spot is not None:
			self.tab.editTabs.setCurrentWidget(self.tab.lootPage)
			if look:
				self.look()

	def look(self):
		loot = self.loot()
		if loot is not None and self.spot is not None:
			self.tab.view.look_at_box(G.Box(tuple(float(v) for v in loot.at[self.spot]), ROOM))

	def _show_spot(self):
		t = self.tab
		loot = self.loot() if self.spot is not None else None
		t.lootItemsList.clear()
		if loot is None:
			t.view.set_loot_picked([])
			t.lootSpotLabel.setText("")
			self._fill_buttons()
			return
		spot = self.spot
		title, places = self.title(loot, spot), loot.places(spot)
		t.view.set_loot_picked(places, title)
		items = loot.items(spot)
		kind, chance = int(loot.kind[spot]), L.percent(loot.chance[spot])
		area = self.area(loot, spot)
		lines = [f"<b>{html.escape(title)}</b> at {', '.join(f'{v:.1f}' for v in loot.at[spot])}{f' ({html.escape(area)})' if area else ''}"]
		if loot.alternatives(spot) > 1:
			lines.append(f"This item spawns at one of {loot.alternatives(spot)} locations ({chance} to spawn here)")
		elif loot.chance[spot] >= 1.0:
			lines.append("100% chance to spawn" if kind != L.CONTAINER else f"100% chance to spawn ({loot.holds(spot):.1f} items on average)")
		elif kind == L.CONTAINER:
			lines.append(f"{chance} to spawn ({loot.holds(spot):.1f} items on average)")
		else:
			lines.append(f"{chance} to spawn")
		if len(places) > 1:
			lines.append(f"This item spawns at one of {len(places)} places (highlighted).")
		if len(items) > 1:
			lines.append(f"{len(items):,} in spawn pool" + (":" if kind == L.CONTAINER else ""))
		t.lootSpotLabel.setText("<br>".join(lines))
		current = None
		for tpl, there, raid in items:
			row = QTreeWidgetItem([t.item_name(tpl), L.percent(there), L.percent(raid)])
			row.setData(0, Qt.ItemDataRole.UserRole, tpl)
			row.setToolTip(0, f"{t.item_name(tpl)} ({tpl})")
			for column in (1, 2):
				row.setTextAlignment(column, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
			t.lootItemsList.addTopLevelItem(row)
			if tpl == self.item or current is None:
				current = row
		_fit(t.lootItemsList)
		if current is not None:
			t.lootItemsList.setCurrentItem(current)
			t.lootItemsList.scrollToItem(current)
		self._fill_buttons()

	def _fill_buttons(self):
		t = self.tab
		loot = self._loots.get(t.location) if self.spot is not None else None
		t.lootLookButton.setEnabled(loot is not None)
		able = loot is not None and loot.kind[self.spot] != L.CONTAINER and t.lootItemsList.currentItem() is not None
		t.lootCopyButton.setEnabled(bool(able))

	def copy(self):
		"""Add a spawn of the item chosen in the list to your spawn file, where this spot is."""
		t, loot = self.tab, self.loot()
		row = t.lootItemsList.currentItem()
		if loot is None or self.spot is None or row is None or loot.kind[self.spot] == L.CONTAINER:
			return None
		spot, item = self.spot, row.data(0, Qt.ItemDataRole.UserRole)
		place = loot.places(spot)[0]
		record = S.spawn_record(item, place, name=t._spawn_name(item), gravity=loot.gravity(spot), random_rotation=loot.random_turn(spot))
		record["template"]["Rotation"] = S.vector(loot.turn(spot))
		t._spawn_item = item
		t._add_spawn(record, loot.location, "Copy loot spot")
		t.statusLabel.setText(f"Added spawn of {t.item_name(item)} where game has {'a quest item' if loot.kind[spot] == L.PLACED else 'loose loot'}.")
		return record


def key_spot(key):
	"""The number of the loot spot a key of the view's names, or None for another key."""
	return key[1] if key is not None and key[0] == LOOT else None


def _count(number):
	"""How many of something, roughly: 12, 1.4, 0.06."""
	return f"{number:,.0f}" if number >= 9.95 else f"{number:.1f}" if number >= 0.95 else f"{number:.2g}"


def _fit(table):
	"""The name column takes the room the narrow ones leave."""
	header = table.header()
	header.setStretchLastSection(False)
	header.setSectionResizeMode(0, header.ResizeMode.Stretch)
	for column in range(1, table.columnCount()):
		header.setSectionResizeMode(column, header.ResizeMode.ResizeToContents)
