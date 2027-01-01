"""SPT Trader Builder: run with  python main.py"""

import logging
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from core import versions
from core.gamedata import GameData
from core.settings import Settings, SettingsError
from ui.main_window import MainWindow, app_icon
from ui.view3d import choose_opengl


def main():
	try:
		settings, problem = Settings.load(), None
	except SettingsError as e:
		settings, problem = None, str(e)
	choose_opengl(bool(getattr(settings, "software_3d", False)))  # (before the application is made)
	app = QApplication(sys.argv)
	app.setWindowIcon(app_icon())  # (every window and dialog, the message boxes before the main window too)
	if problem:
		QMessageBox.critical(None, "Settings", problem)
		return 1
	if settings.debug_logging:
		logging.basicConfig(filename="spt_trader_builder.log", level=logging.DEBUG)
	while True:
		window = open_window(settings)
		code = app.exec()
		if not window.reopen:  # (closed for good, not to come back for another SPT version)
			return code
		window.deleteLater()


def open_window(settings):
	"""The main window, for the SPT version and game data the settings say."""
	database = settings.resolve("database_folder")
	version = versions.use(versions.choose(settings.game_version, database))
	if versions.detect(database) not in (None, version):  # (the folder is another version's: its data would be wrong here)
		database = None
	window = MainWindow(settings, GameData(database, settings.language))
	window.show()
	QTimer.singleShot(0, window.restore_last_files)  # (once the window is up: the files that were open, if that setting is on)
	return window


if __name__ == "__main__":
	sys.exit(main())
