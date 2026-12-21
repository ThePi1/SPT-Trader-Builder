"""Shared test data: the base game's own files, which are known to be valid.

The quests and the English text come from the game data bundled with the app (data/database,
copied from SPT 4.1.6 by tools/bundle_database.py). The trader files are fixtures: Mechanic's assort
(589 offers) and every trader's quest locks (tests/fixtures/questassort), because the bundle does not
hold the trader folders; they are the same in SPT 4.0.13 and 4.1.6.
"""

import json
from pathlib import Path

import pytest

DATABASE = Path(__file__).resolve().parents[1] / "data" / "database"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
MECHANIC = "5a7c2eca46aef81a7ca2145d"


def _load(path):
	return json.loads(Path(path).read_bytes().decode("utf-8-sig"))


@pytest.fixture(autouse=True)
def no_real_reference_files(tmp_path, monkeypatch):
	"""The reference files the user has added to the program are not part of any test: every test starts with none."""
	monkeypatch.setattr("core.references.REFERENCES_FILE", tmp_path / "no_references.json")


@pytest.fixture(autouse=True)
def no_real_last_files(tmp_path_factory, monkeypatch):
	"""Nor is the list of files open when the program was last closed (data/last_files.json): "Load last files on open" is
	on by default, so a test window that opens a file would otherwise write it. (In a folder of its own: some tests count
	the files in theirs.)"""
	monkeypatch.setattr("core.last_files.LAST_FILES_FILE", tmp_path_factory.mktemp("last_files") / "last_files.json")


@pytest.fixture(autouse=True)
def no_imported_maps(tmp_path, monkeypatch):
	"""Nor are the maps imported on this computer (data/maps): every test starts with none."""
	monkeypatch.setattr("maps.mapdata.MAPS_DIR", tmp_path / "no_maps")


@pytest.fixture(autouse=True)
def no_waiting_for_an_answer(monkeypatch):
	"""A message box a test didn't expect would wait forever for someone to click it: it fails the test instead, saying what
	it asked. A test that expects one puts its own answer in place (with monkeypatch, so the next test starts without it)."""
	try:
		from PySide6.QtWidgets import QMessageBox
	except ImportError:
		return

	def unexpected(kind):
		def box(_parent=None, title="", text="", *_args, **_more):
			raise AssertionError(f"An unexpected message box (QMessageBox.{kind}): {title}: {text}")

		return box

	for kind in ("question", "information", "warning", "critical"):
		monkeypatch.setattr(QMessageBox, kind, unexpected(kind))


@pytest.fixture(scope="session")
def vanilla_quests():
	return _load(DATABASE / "templates" / "quests.json")


@pytest.fixture(scope="session")
def vanilla_locale():
	return _load(DATABASE / "locales" / "global" / "en.json")


@pytest.fixture(scope="session")
def vanilla_assort():
	return _load(FIXTURES / "assort_mechanic.json")


@pytest.fixture(scope="session")
def vanilla_questassort():
	"""Mechanic's quest locks: {started, success, fail: {offer id: quest id}}."""
	return _load(FIXTURES / "questassort" / f"{MECHANIC}.json")


@pytest.fixture(scope="session")
def vanilla_questassorts():
	"""Every trader's quest locks in tests/fixtures/questassort: {trader id: {started, success, fail}}."""
	return {path.stem: _load(path) for path in sorted((FIXTURES / "questassort").glob("*.json"))}
