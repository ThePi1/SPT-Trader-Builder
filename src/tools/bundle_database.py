"""Copy the game data the app reads from an SPT database folder into data/games/<version>/database, so the
app can show item and trader names without the user choosing a folder.

    python tools/bundle_database.py "<SPT_Data/database folder>" [--languages en,ru]

The version is the source folder's own (core.versions.detect). The source folder is only read. The locations and traders
folders are never touched (the traders come from the version's traders.json). globals.json is cut down to the composite
items (ItemPresets). The files are written without spaces, and the quests' own text, which they have in every language
since SPT 5.0 (two thirds of the file), goes into the locale files of the languages asked for (core.questtext).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.gamedata import (  # noqa: E402
	ACHIEVEMENTS, CUSTOMIZATION, EQUIPMENT_PRESETS, GLOBALS, HANDBOOK, HIDEOUT_AREAS, ITEMS, LANGUAGES, QUESTS, locale_file,
)
from core import versions  # noqa: E402
from core.jsonio import read_json, write_json  # noqa: E402
from core.questtext import split_quest_text  # noqa: E402

PLAIN_FILES = (ITEMS, QUESTS, HANDBOOK, ACHIEVEMENTS, CUSTOMIZATION, EQUIPMENT_PRESETS, HIDEOUT_AREAS, LANGUAGES)


def bundle(source, target, languages):
	source, target = Path(source), Path(target)
	copied, own_text = [], {}
	for relative in PLAIN_FILES + tuple(locale_file(lang) for lang in languages):
		src = source / relative
		if not src.is_file():
			print(f"missing, skipped: {relative}")
			continue
		(target / relative).parent.mkdir(parents=True, exist_ok=True)
		data = read_json(src)
		if relative == QUESTS:  # (before the locale files, which take their text)
			data, own_text = split_quest_text(data)
		for lang in languages:
			if relative == locale_file(lang):
				data = {**data, **own_text.get(lang, {})}
		write_json(target / relative, data, indent=None)
		copied.append(relative)
	globals_file = source / GLOBALS
	if globals_file.is_file():
		(target / GLOBALS).parent.mkdir(parents=True, exist_ok=True)
		write_json(target / GLOBALS, {"ItemPresets": read_json(globals_file).get("ItemPresets", {})}, indent=None)
		copied.append(GLOBALS)
	return copied


def main():
	parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	parser.add_argument("source", help="the SPT_Data/database folder")
	parser.add_argument("--languages", default="en", help="comma separated language codes to include (default en)")
	parser.add_argument("--target", help="where to (default: the database folder of the source's SPT version in data/games)")
	args = parser.parse_args()
	version = versions.detect(args.source)
	if version is None:
		sys.exit(f"Not an SPT_Data/database folder: {args.source}")
	args.target = args.target or str(version.database)
	copied = bundle(args.source, args.target, [x.strip() for x in args.languages.split(",") if x.strip()])
	print(f"Copied {len(copied)} files into {args.target}")


if __name__ == "__main__":
	main()
