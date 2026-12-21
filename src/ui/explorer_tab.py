"""The Schema tab: browse what a quest, task, reward ... is made of, and check any JSON file."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QListWidgetItem, QTabWidget, QTableWidgetItem, QTreeWidgetItem, QWidget

from core import jsonio
from core import settings as S
from schema import explorer
from schema.issues import ERROR
from ui.compiled.ui_browse_page import Ui_BrowseForm
from ui.compiled.ui_check_page import Ui_CheckForm
from ui.compiled.ui_explorer_tab import Ui_ExplorerForm
from ui.problems import ERROR_COLOR, WARNING_COLOR
from ui.tabs import fill_tabs

ROLE = Qt.ItemDataRole.UserRole


class BrowsePage(QWidget, Ui_BrowseForm):
	"""The layout is ui/designer/browse_page.ui: the tree on the left, the description and field table on the right."""

	def __init__(self, settings=None, parent=None):
		super().__init__(parent)
		self.setupUi(self)
		self.settings = settings
		for title, specs in explorer.all_specs():
			top = QTreeWidgetItem([title])
			font = top.font(0)
			font.setBold(True)
			top.setFont(0, font)
			self.tree.addTopLevelItem(top)
			for spec in specs:
				child = QTreeWidgetItem([spec.label])
				child.setData(0, ROLE, spec)
				top.addChild(child)
		self.tree.expandAll()
		for i, width in enumerate((170, 170, 120, 70)):
			self.table.setColumnWidth(i, width)
		self.splitter.setSizes([260, 640])
		self.tree.currentItemChanged.connect(self._selected)

	def refresh(self):
		"""Draw the open description again (a setting changed)."""
		self._selected(self.tree.currentItem(), None)

	def _selected(self, item, _previous):
		spec = item.data(0, ROLE) if item else None
		self.table.setRowCount(0)
		if spec is None:
			self.title.setText("")
			self.note.setText("")
			self.where.setText("")
			self.commonLabel.setText("")
			return
		self.title.setText(spec.label)
		self.note.setText(spec.note)
		if spec.group in ("task", "subtask", "reward"):
			self.where.setText("Used in base SPT for: " + (", ".join(spec.vanilla_timing_use) or "nothing"))
		else:
			self.where.setText("")
		self.commonLabel.setText("This type is marked as commonly used." if spec.common else "This type is marked as <b>not</b> commonly used.")
		rows = explorer.field_rows(spec)
		mark = getattr(self.settings, "mark_uncommon_fields", True)
		self.table.setRowCount(len(rows))
		for r, row in enumerate(rows):
			for c, value in enumerate(row[:5]):
				cell = QTableWidgetItem(value)
				if row[5] and mark:
					cell.setForeground(Qt.GlobalColor.gray)
				self.table.setItem(r, c, cell)
		managed = ", ".join(spec.managed)
		if managed:
			self.where.setText((self.where.text() + "\n" if self.where.text() else "") + f"Filled in by the app: {managed}")


class CheckPage(QWidget, Ui_CheckForm):
	"""Open any JSON file and see what is wrong with it. The layout is ui/designer/check_page.ui."""

	def __init__(self, get_quests, get_locale, gamedata=None, settings=None, parent=None):
		super().__init__(parent)
		self.setupUi(self)
		self.get_quests, self.get_locale, self.gamedata, self.settings = get_quests, get_locale, gamedata, settings
		self.openButton.clicked.connect(lambda _checked=False: self.open_file())
		self.kind.addItem("Detect automatically", None)
		for value, label in explorer.FILE_KINDS:
			self.kind.addItem(label, value)
		self.kind.currentIndexChanged.connect(lambda _i: self.run())
		self.with_open.stateChanged.connect(lambda _s: self.run())
		self.data, self.name = None, ""

	def open_file(self):
		path, _ = QFileDialog.getOpenFileName(self, "Open file to check", "", "JSON files (*.json);;All files (*)")
		if path:
			self.load(path)

	def load(self, path):
		try:
			self.data = jsonio.read_json(path)
		except (OSError, ValueError) as e:
			self.data = None
			self.summary.setText(f"Unable to read file: {e}")
			self.list.clear()
			return
		self.name = path
		self.run()

	def run(self):
		self.list.clear()
		if self.data is None:
			return
		kind = self.kind.currentData() or explorer.detect_kind(self.data)
		if kind is None:
			self.summary.setText("Unable to automatically determine file type, select above.")
			return
		quests = self.get_quests() if self.with_open.isChecked() else None
		locale = self.get_locale() if self.with_open.isChecked() else None
		issues = explorer.check(self.data, kind, quests or None, locale or None, self.gamedata)
		label = dict(explorer.FILE_KINDS)[kind]
		errors = sum(1 for i in issues if i.level == ERROR)
		self.summary.setText(
			f"{self.name}\nChecked as: {label}. " + ("No problems found." if not issues else f"{errors} error{'' if errors == 1 else 's'}, {len(issues) - errors} warning{'' if len(issues) - errors == 1 else 's'}")
		)
		most = S.limit(self.settings, "explorer_max_problems")
		for issue in sorted(issues, key=lambda i: i.level != ERROR)[:most]:
			item = QListWidgetItem(f"{issue.where() or 'File'}: {issue.message}")
			item.setForeground(ERROR_COLOR if issue.level == ERROR else WARNING_COLOR)
			self.list.addItem(item)
		if len(issues) > most:
			self.list.addItem(QListWidgetItem(f"...and {len(issues) - most} more not shown (see Settings > Lists)."))


class ExplorerTab(QTabWidget, Ui_ExplorerForm):
	"""The two pages (names and order) are in ui/designer/explorer_tab.ui."""

	def __init__(self, get_quests, get_locale, gamedata=None, settings=None, parent=None):
		super().__init__(parent)
		self.setupUi(self)
		self.browse = BrowsePage(settings)
		self.check = CheckPage(get_quests, get_locale, gamedata, settings)
		fill_tabs(self, self, {"page_browse": self.browse, "page_check": self.check})
