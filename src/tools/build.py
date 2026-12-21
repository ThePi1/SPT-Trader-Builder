"""Build the Windows program:  python tools/build.py   (needs: pip install pyinstaller)

Makes dist/SPTTraderBuilder/ with the program, a lib/ folder (Python and Qt; PyInstaller calls it _internal
unless told otherwise), a data/ folder next to it (settings.ini with every setting at its default, the bundled game
data) and LICENSE (the MIT License and the notice for the SPT files; it must go with the program). Your own files in
data/ stay out: your settings (the shipped settings.ini has only the comments of yours), saved items, reference list
and imported maps. Run tools/bundle_database.py first to include the game data.

The .exe gets a version resource (the name, version and maker under Properties > Details) from data/version.txt and
LICENSE's copyright line. Build with a PyInstaller whose bootloader you compiled yourself: see "Version, build and
release" in DEVELOPING.md.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # (run as python tools/build.py: the program's own modules are in ROOT)
from core.settings import default_ini_text  # noqa: E402
NAME = "SPTTraderBuilder"
PRODUCT = "SPT Trader Builder"
CONTENTS_DIR = "lib"  # the folder for everything but the .exe and our own data/ (PyInstaller's default is _internal)
LICENSE_FILE = ROOT.parent / "LICENSE"  # in the root of the repository
VERSION_FILE = ROOT / "data" / "version.txt"


def add_license(out):
	"""Copy LICENSE next to the built program. Raises FileNotFoundError if there is no LICENSE."""
	shutil.copyfile(LICENSE_FILE, Path(out) / LICENSE_FILE.name)


def version_numbers(text):
	"""The four numbers Windows keeps for a version, from data/version.txt's text: "2.0.2-tbt" is (2, 0, 2, 0)."""
	numbers = [int(n) for n in re.findall(r"\d+", text.strip().split("-")[0])][:4]
	if not numbers:
		raise ValueError(f"No version number in {text!r}")
	return tuple(numbers + [0] * (4 - len(numbers)))


def copyright_line(license_text):
	"""The MIT License's "Copyright (c) <year> <holder>" line."""
	match = re.search(r"^Copyright \(c\) .+$", license_text, re.MULTILINE)
	if not match:
		raise ValueError("LICENSE has no copyright line")
	return match.group(0).strip()


def version_info_text(version_text, license_text):
	"""The .exe's version resource, in the form PyInstaller's --version-file reads."""
	numbers = version_numbers(version_text)
	version = ".".join(str(n) for n in numbers[:3])
	holder = copyright_line(license_text).split(" ", 3)[3]  # (after "Copyright (c) <year>")
	strings = [
		("CompanyName", holder),
		("FileDescription", PRODUCT),
		("FileVersion", version),
		("InternalName", NAME),
		("LegalCopyright", copyright_line(license_text) + ". MIT License."),
		("OriginalFilename", f"{NAME}.exe"),
		("ProductName", PRODUCT),
		("ProductVersion", version),
	]
	table = ",\n".join(f"          StringStruct({key!r}, {value!r})" for key, value in strings)
	return (
		"VSVersionInfo(\n"
		f"  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004,"
		" fileType=0x1, subtype=0x0, date=(0, 0)),\n"
		"  kids=[\n"
		"    StringFileInfo([\n"
		"      StringTable('040904B0', [\n"
		f"{table},\n"
		"      ])\n"
		"    ]),\n"
		"    VarFileInfo([VarStruct('Translation', [1033, 1200])]),\n"
		"  ]\n"
		")\n"
	)


def write_version_info(folder):
	"""Write the version resource for PyInstaller into folder, and return its path."""
	folder = Path(folder)
	folder.mkdir(parents=True, exist_ok=True)
	path = folder / "version_info.txt"
	text = version_info_text(VERSION_FILE.read_text(encoding="utf-8"), LICENSE_FILE.read_text(encoding="utf-8"))
	path.write_text(text, encoding="utf-8")
	return path


def main():
	if not LICENSE_FILE.is_file():
		sys.exit(f"{LICENSE_FILE} is missing: the build has to include it.")
	version_info = write_version_info(ROOT / "build")
	subprocess.check_call([
		sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", NAME,
		"--contents-directory", CONTENTS_DIR,
		"--paths", str(ROOT), "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"),
		"--specpath", str(ROOT / "build"), "--icon", str(ROOT / "data" / "icon.ico"),
		"--version-file", str(version_info),
		# the schema's two JSON files are read next to the schema code
		"--add-data", f"{ROOT / 'schema' / 'server_models.json'}{os.pathsep}schema",
		"--add-data", f"{ROOT / 'schema' / 'vanilla_profile.json'}{os.pathsep}schema",
		# and the places found by name next to the maps code
		"--add-data", f"{ROOT / 'maps' / 'places.json'}{os.pathsep}maps",
		str(ROOT / "main.py"),
	])
	out = ROOT / "dist" / NAME
	data = out / "data"
	if data.exists():
		shutil.rmtree(data)
	shutil.copytree(ROOT / "data", data, ignore=_left_out)
	write_settings(data)
	add_license(out)
	print(f"Built {out}")


def write_settings(data, template=None):
	"""Write data/settings.ini with every setting at its default (core.settings.default_ini_text), with the comments
	of template (default: your data/settings.ini; none if there is none)."""
	template = Path(template) if template else ROOT / "data" / "settings.ini"
	text = ""
	if template.is_file():
		with open(template, encoding="utf-8", newline="") as f:  # (its line endings kept)
			text = f.read()
	(Path(data) / "settings.ini").write_text(default_ini_text(text), encoding="utf-8", newline="")


LEFT_OUT = {"my_items.json", "references.json", "last_files.json", "settings.ini"}  # yours, in data/ (settings.ini is written anew: write_settings)
LEFT_OUT_FOLDERS = {"maps"}  # data/maps: the maps imported from your game (the game's own data: never shared)


def _left_out(folder, names):
	"""What of data/ isn't copied into the program's data/ folder."""
	top = Path(folder) == ROOT / "data"
	return [n for n in names if top and (n in LEFT_OUT or n in LEFT_OUT_FOLDERS)]


if __name__ == "__main__":
	main()
