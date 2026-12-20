"""Small dialogs: About, Check for updates, Settings."""

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
	QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
	QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from core import settings as S
from schema import choices
from ui import updates
from ui.compiled.ui_about_dialog import Ui_AboutForm
from ui.compiled.ui_settings_dialog import Ui_SettingsForm
from ui.compiled.ui_updates_dialog import Ui_UpdatesForm

APP_NAME = "SPT Trader Builder"


def _link(url):
	return f'<a href="{url}">{url}</a>'


class AboutDialog(QDialog, Ui_AboutForm):  # (the layout is ui/designer/about_dialog.ui)
	def __init__(self, version, project_url, parent=None):
		super().__init__(parent)
		self.setupUi(self)
		self.label.setText(f"<p>Made with \u2665 by the SPT Trader Builder Team</p><p>{version}</p><p>{_link(project_url)}</p>")


class UpdatesDialog(QDialog, Ui_UpdatesForm):  # (ui/designer/updates_dialog.ui)
	def __init__(self, status, parent=None):
		super().__init__(parent)
		self.setupUi(self)
		self.show_status(status)

	def show_status(self, status):
		text = (
			f"<p>Current version: {status.local_version}</p><p>Latest version: {status.latest_display}</p>"
			f"<p>{status.text}</p><p>{_link(status.project_url)}</p>"
		)
		self.label.setText(text)


_LABELS = {
	"debug_logging": "Write a detailed log",
	"copy_locale_to_all_languages": "Copy locale into every language file",
	"save_asks_for_file": "Always ask for a file name when saving",
	"load_last_files": "Load last files on open",
	"enable_debug_options": "Enable debug options",
	"database_folder": "SPT database folder",
	"language": "Language for names",
	"quest_icon": "Icon",
	"side": "Available to",
	"trader": "Trader",
	"show_all_fields": "Show every option",
	"show_json_preview": "Show the JSON",
	"mark_uncommon_fields": "Mark uncommon fields in the Schema tab",
	"software_3d": "Draw the 3D map without the graphics card",
	"locale_max_entries": "Locale tab",
	"lookup_max_rows": "ID Lookup and pickers",
	"problems_max_shown": "Problems under the quests",
	"explorer_max_problems": "Schema file check",
	"version_file": "Version file",
	"version_url": "Latest version address",
	"project_url": "Project address",
}
_TIPS = {
	"debug_logging": "Writes spt_trader_builder.log next to the program, for troubleshooting.",
	"copy_locale_to_all_languages": "When you save the locale file, also add the text of the open quests to the other languages' files in the same folder. Entries those files already have are kept.",
	"save_asks_for_file": "Save normally writes to the file that was opened or last saved to. Turn this on to choose a file name every time (the dialog starts at that file).",
	"load_last_files": "When the program starts, open the quest, locale, trader assort and quest assort files that were open when you last closed it. It asks the same questions as File > Open (the trader, for an assort). Imported files are not reopened.",
	"enable_debug_options": "Adds a Debug menu next to Help, with tools for checking and rebuilding files. They only write the new files you choose.",
	"database_folder": "Your SPT_Data/database folder. Empty uses the data that comes with the program. It is only read, never changed.",
	"language": "Language used for item and trader names (en, ru, de, ...).",
	"quest_icon": "The icon new quests start with.",
	"show_all_fields": "Show rarely used options without clicking More options.",
	"mark_uncommon_fields": "Grey out the uncommon fields (the ones under More options) in the Schema tab's field tables. Off shows every field in normal text.",
	"software_3d": "The Zones tab's 3D map normally uses the graphics card. Turn this on if the map stays black or the program closes when the tab opens: drawing is then slower. Restart the program after changing it.",
	"locale_max_entries": "The most entries the Locale tab lists. Search to find the rest.",
	"lookup_max_rows": "The most rows ID Lookup and the id pickers list. Type more to narrow them down.",
	"problems_max_shown": "The most problems listed under the quests. The count above the list is always the full total.",
	"explorer_max_problems": "The most problems listed after checking a file in the Schema tab.",
}
_TABS = (
	("General", ("debug_logging", "copy_locale_to_all_languages", "save_asks_for_file", "load_last_files", "enable_debug_options", "show_all_fields", "show_json_preview", "mark_uncommon_fields", "software_3d")),
	("Game data", ("database_folder", "language")),
	("New quests", ("quest_icon", "side", "trader")),
	("Lists", ("locale_max_entries", "lookup_max_rows", "problems_max_shown", "explorer_max_problems")),
	("Updates", ("version_file", "version_url", "project_url")),
)


class SettingsDialog(QDialog, Ui_SettingsForm):
	"""Edits the settings; OK saves them to settings.ini. The window is ui/designer/settings_dialog.ui;
	its tabs and their controls are made from the list of settings, but for the Loot tab's table (LootMultipliers).
	loot: ({map key: its name}, {map key (lower case): (SPT's looseLootMultiplier, staticLootMultiplier)}) for that table."""

	def __init__(self, settings, gamedata=None, parent=None, loot=None):
		super().__init__(parent)
		self.setupUi(self)
		self.settings, self.controls = settings, {}
		for title, keys in _TABS:
			page = QWidget()
			form = QFormLayout(page)
			for key in keys:
				control = self._make(S.BY_KEY[key], gamedata)
				control.setToolTip(_TIPS.get(key, ""))
				self.controls[key] = control
				form.addRow(_LABELS[key], control)
			self.tabs.addTab(page, title)
		maps, defaults = loot or ({}, {})
		self.loot = LootMultipliers(settings, maps or {key: key for key in sorted(defaults)}, defaults)
		self.tabs.insertTab(self.tabs.count() - 1, self.loot, "Loot")  # (before Updates)
		self.resize(  # (every tab's name in view, and room for the Loot page's table)
			max(self.sizeHint().width(), self.tabs.tabBar().sizeHint().width() + 2 * self.layout().contentsMargins().left() + 8), max(self.sizeHint().height(), 480),
		)

	def _make(self, setting, gamedata):
		value = getattr(self.settings, setting.key)
		if setting.kind == "bool":
			box = QCheckBox()
			box.setChecked(value)
			return box
		if setting.kind == "int":
			spin = QSpinBox()
			spin.setRange(S.MIN_LIMIT, S.MAX_LIMIT)
			spin.setSingleStep(100)
			spin.setSuffix(" entries")
			spin.setValue(value)
			return spin
		if setting.key == "side":
			combo = QComboBox()
			for v, label in choices.SIDES:
				combo.addItem(label, v)
			combo.setCurrentIndex(max(0, combo.findData(value)))
			return combo
		if setting.key == "trader":
			combo = QComboBox()
			combo.addItem("(none)", "")
			for v, label in choices.get("traders", gamedata):
				combo.addItem(label, v)
			combo.setCurrentIndex(max(0, combo.findData(value)))
			return combo
		if setting.key == "database_folder":
			return _FolderEdit(value)
		entry = QLineEdit(str(value))
		return entry

	def values(self):
		out = {}
		for key, control in self.controls.items():
			if isinstance(control, QCheckBox):
				out[key] = control.isChecked()
			elif isinstance(control, QSpinBox):
				out[key] = control.value()
			elif isinstance(control, QComboBox):
				out[key] = control.currentData()
			elif isinstance(control, _FolderEdit):
				out[key] = control.text()
			else:
				out[key] = control.text().strip()
		out.update(self.loot.values())
		return out

	def accept(self):
		try:
			self.settings.update(self.values())
		except ValueError as e:
			QMessageBox.warning(self, "Settings", str(e))
			return
		except OSError as e:
			QMessageBox.warning(self, "Settings", f"The settings could not be saved.\n\n{e}")
			return
		super().accept()


LOOT_NOTE = (
	"The Loot page works out its chances with each map's loot multipliers from your SPT files (shown in grey). If your "
	"server uses other values, enter them here; leave a box empty to use SPT's."
)
LOOT_UNKNOWN = "No SPT files with loot were found, so SPT's values aren't known (?)."
LOOT_COLUMNS = (("loose_loot_multipliers", "Loose loot"), ("container_loot_multipliers", "Containers"))
LOOT_TIPS = {
	"loose_loot_multipliers": "looseLootMultiplier (SPT_Data/configs/location.json): scales how many loose loot spots a raid uses.",
	"container_loot_multipliers": "staticLootMultiplier (SPT_Data/configs/location.json): scales how many items each container gets.",
}


class LootMultipliers(QWidget):
	"""Settings > Loot: a map's loot multipliers where they differ from SPT's own, for the Loot page's chances. A row a map;
	an empty box is SPT's value (its placeholder). Maps the table doesn't list keep what the file says."""

	def __init__(self, settings, maps, defaults):
		super().__init__()
		self.kept = {key: S.map_multipliers(settings, key) for key, _title in LOOT_COLUMNS}
		layout = QVBoxLayout(self)
		note = QLabel(LOOT_NOTE if defaults else f"{LOOT_NOTE} {LOOT_UNKNOWN}")
		note.setWordWrap(True)
		layout.addWidget(note)
		self.table = QTableWidget(len(maps), 1 + len(LOOT_COLUMNS))
		self.table.setHorizontalHeaderLabels(["Map"] + [title for _key, title in LOOT_COLUMNS])
		self.table.verticalHeader().hide()
		self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
		self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
		self.boxes = {}  # {(map key, setting key): its QLineEdit}
		for row, (key, name) in enumerate(maps.items()):
			item = QTableWidgetItem(name)
			item.setFlags(Qt.ItemFlag.ItemIsEnabled)
			self.table.setItem(row, 0, item)
			spt = defaults.get(key.lower())
			for column, (setting, _title) in enumerate(LOOT_COLUMNS, 1):
				box = QLineEdit()
				numbers = QDoubleValidator(0.0, S.MOST_MULTIPLIER, 3, box)
				numbers.setLocale(QLocale.c())  # (a point for the decimals, as the file has them, whatever the computer's language)
				numbers.setNotation(QDoubleValidator.Notation.StandardNotation)
				box.setValidator(numbers)
				box.setFrame(False)
				box.setPlaceholderText(f"{spt[column - 1]:g}" if spt else "?")
				if key.lower() in self.kept[setting]:
					box.setText(f"{self.kept[setting][key.lower()]:g}")
				box.setToolTip(LOOT_TIPS[setting])
				self.table.setCellWidget(row, column, box)
				self.boxes[(key.lower(), setting)] = box
		layout.addWidget(self.table, 1)
		reset = QPushButton("Use SPT's values")
		reset.clicked.connect(lambda: [box.clear() for box in self.boxes.values()])
		buttons = QHBoxLayout()
		buttons.addWidget(reset)
		buttons.addStretch(1)
		layout.addLayout(buttons)

	def values(self):
		"""{setting key: its text} (map=number, ...): the boxes filled in, and what the file has for maps not listed."""
		out = {}
		for setting, _title in LOOT_COLUMNS:
			chosen = {name: f"{value:g}" for name, value in self.kept[setting].items()}
			for (name, which), box in self.boxes.items():
				if which == setting:
					text = box.text().strip()
					if text:
						try:
							chosen[name] = f"{float(text):g}"
						except ValueError:
							chosen[name] = text  # (the saving says what is wrong with it)
					else:
						chosen.pop(name, None)
			out[setting] = ", ".join(f"{name}={text}" for name, text in sorted(chosen.items()))
		return out


class _FolderEdit(QWidget):
	def __init__(self, value):
		super().__init__()
		row = QHBoxLayout(self)
		row.setContentsMargins(0, 0, 0, 0)
		self.entry = QLineEdit(value)
		browse = QPushButton("Browse...")
		browse.clicked.connect(self._browse)
		row.addWidget(self.entry, 1)
		row.addWidget(browse)

	def _browse(self):
		folder = QFileDialog.getExistingDirectory(self, "SPT database folder", self.entry.text())
		if folder:
			self.entry.setText(folder)

	def text(self):
		return self.entry.text().strip()
