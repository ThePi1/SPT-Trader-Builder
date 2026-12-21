"""The build script puts LICENSE next to the built program (the build itself is run by hand), and LICENSE says what it must."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build


def license_text():
	return (ROOT / "LICENSE").read_bytes().decode("utf-8").replace("\r\n", "\n")


def test_the_license_file_is_in_the_root_of_the_repository_and_there_is_no_separate_notice():
	assert build.LICENSE_FILE == ROOT / "LICENSE" and build.LICENSE_FILE.is_file()
	assert not (ROOT / "NOTICE.txt").exists()


def test_add_license_copies_it_next_to_the_program(tmp_path):
	build.add_license(tmp_path)
	assert (tmp_path / "LICENSE").read_bytes() == build.LICENSE_FILE.read_bytes()


def test_a_missing_license_stops_the_build(tmp_path, monkeypatch):
	monkeypatch.setattr(build, "LICENSE_FILE", tmp_path / "gone" / "LICENSE")
	with pytest.raises(FileNotFoundError):
		build.add_license(tmp_path)
	with pytest.raises(SystemExit):
		build.main()  # (it checks before it starts PyInstaller)


def test_the_license_has_the_mit_text_and_then_the_spt_section():
	text = license_text()
	assert text.startswith('Unless otherwise specified in the "SPT data files" section below, this software is licensed under the MIT')
	mit, spt = text.index("MIT License\n"), text.index("SPT data files\n", 10)
	assert 0 < mit < text.index("Permission is hereby granted") < text.index("THE SOFTWARE IS PROVIDED") < spt  # (MIT first, whole)
	section = text[spt:]
	for needed in (
		"CC BY-NC-SA 4.0", "src/data/database/", "src/schema/server_models.json", "src/schema/vanilla_profile.json", "src/tests/fixtures/",
		"Single Player Tarkov", "Refringing", "https://github.com/SP-Tushonka/server-csharp", "https://github.com/sp-tarkov/server-csharp", "modified",
		"https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.txt", "is not associated with the SPT project",
		"UNLESS OTHERWISE SEPARATELY UNDERTAKEN BY THE LICENSOR", "absolute disclaimer and\n     waiver of all liability.",
	):
		assert needed in section, needed


def test_every_path_the_license_names_exists():
	text = license_text()
	paths = [line.strip() for line in text[text.index("\nSPT data files\n"):].splitlines() if line.startswith("  src/")]
	assert len(paths) == 4
	for path in paths:
		assert (ROOT / path).exists(), path


def test_the_version_numbers_come_from_version_txt():
	assert build.version_numbers("2.0.2-tbt\r\n") == (2, 0, 2, 0)
	assert build.version_numbers("1.2") == (1, 2, 0, 0)
	with pytest.raises(ValueError):
		build.version_numbers("unknown")


def test_the_exe_gets_a_version_resource_pyinstaller_can_read(tmp_path):
	versioninfo = pytest.importorskip("PyInstaller.utils.win32.versioninfo")
	path = tmp_path / "version_info.txt"
	path.write_text(build.version_info_text("2.0.2-tbt\r\n", license_text()), encoding="utf-8")
	info = versioninfo.load_version_info_from_text_file(str(path))
	strings = {s.name: s.val for s in info.kids[0].kids[0].kids}
	assert strings == {
		"CompanyName": "SPT Trader Builder Team",
		"FileDescription": "SPT Trader Builder",
		"FileVersion": "2.0.2",
		"InternalName": "SPTTraderBuilder",
		"LegalCopyright": "Copyright (c) 2025 SPT Trader Builder Team. MIT License.",
		"OriginalFilename": "SPTTraderBuilder.exe",
		"ProductName": "SPT Trader Builder",
		"ProductVersion": "2.0.2",
	}
	assert (info.ffi.fileVersionMS, info.ffi.fileVersionLS) == ((2 << 16) | 0, (2 << 16) | 0)


def test_the_build_writes_the_version_resource_of_this_version(tmp_path):
	path = build.write_version_info(tmp_path / "build")
	version = ".".join(str(n) for n in build.version_numbers(build.VERSION_FILE.read_text(encoding="utf-8"))[:3])
	text = path.read_text(encoding="utf-8")
	assert f"('ProductVersion', '{version}')" in text and f"('FileVersion', '{version}')" in text


def test_the_maps_imported_from_your_game_and_your_own_files_stay_out_of_the_program():
	data = build.ROOT / "data"
	assert set(build._left_out(str(data), ["maps", "database", "settings.ini", "my_items.json", "references.json"])) == {
		"maps", "my_items.json", "references.json", "settings.ini",  # (settings.ini is written anew: see below)
	}
	assert build._left_out(str(data / "database"), ["maps", "locales"]) == []  # (only data/'s own)


def test_the_program_ships_every_setting_at_its_default_with_only_the_comments_of_your_settings(tmp_path):
	from core.settings import SETTINGS, Settings

	yours = tmp_path / "yours.ini"
	yours.write_bytes(
		b"# Settings for the SPT Trader Builder.\r\n\r\n[general]\r\n# Write a detailed log.\r\ndebug_logging = true\r\n"
		b"enable_debug_options = true\r\nmy_own_key = something\r\n\r\n[data]\r\n# Your SPT_Data/database folder.\r\n"
		b"database_folder = X:/somewhere/SPT/SPT_Data/database\r\n\r\n[lists]\r\nlookup_max_rows = 7000\r\n"
		b"\r\n[mine]\r\nnote = only mine\r\n"
	)
	shipped = tmp_path / "data"
	shipped.mkdir()
	build.write_settings(shipped, yours)
	text = (shipped / "settings.ini").read_bytes().decode("utf-8")
	assert Settings.load(shipped / "settings.ini").values() == {s.key: s.default for s in SETTINGS}
	assert "# Write a detailed log.\r\ndebug_logging = false\r\n" in text and "# Your SPT_Data/database folder.\r\ndatabase_folder = \r\n" in text
	assert "X:/somewhere" not in text and "my_own_key" not in text and "only mine" not in text and "7000" not in text
	assert "software_3d = false\r\n" in text  # (a setting your file lacks is added)
	build.write_settings(shipped, tmp_path / "none.ini")  # (no settings file of yours: the defaults alone)
	assert Settings.load(shipped / "settings.ini").values() == {s.key: s.default for s in SETTINGS}
