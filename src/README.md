# SPT Trader Builder

Work in progress.

## Run

    pip install -r requirements.txt
    python main.py

In Settings > Game data, point "SPT database folder" at your SPT_Data/database folder to use your own game files (items,
quests and text, in the language you choose) instead of the copy that comes with the program. It is only read, never
changed. The list of traders is the program's own (`data/traders.json`); a trader that isn't in it can still be used by
its id (paste it into the trader box).

## Tabs

Quests (outline tree and forms, text boxes, problems list), Locale (the whole locale file), Trader (assort and quest assort),
Composite items (your saved items, plus the base game's), Quest Graph, Zones (quest zones on a 3D view of the imported maps),
Find IDs, Schema Explorer. Each file (quests, locale, assort,
quest assort) is opened and saved on its own from the File menu; any of them can be started from nothing.

## Opening, importing and saving

The program holds four things at once: quests, locale (the text), a trader's assort and its quest assort (the file that locks offers to quests). The strip along
the bottom shows each one: how many entries it has, whether it is saved, and the file Save writes to. Click a segment
for its menu (the same entries are under File).

- Open replaces what is held and links the file, so Save writes back to it. New (empty) starts over.
- Import adds the contents of other files to what is held, and keeps the link. File > Import files... (Ctrl+I) takes any
  number of files of any kind, and so does dropping files or a folder on the window; a section's own Import... takes
  files of that kind. A window shows what would be added and what clashes (the same quest id, offer id, or locale key with
  other text) before anything changes. Clashes can keep what you have, use the imported one, or keep both (the imported
  quest or offer gets new ids; its text and locks follow it). Locale files add only the text of the quests by default.
- Save writes to the linked file, or asks for a name when there is none. Settings > General > "Always ask for a file name
  when saving" makes it ask every time. Importing five quest files and saving gives one file.
- The window title is the program's name, with * when anything is unsaved.
- Imported quests show the file they came from in the outline, in brackets, until the quests are opened afresh. Right-click
  a quest to remove all the quests imported from that file (their text stays in the locale).
- Export: select quests in the outline (Ctrl-click for several), then File > Quests > Export selected quests... or the
  right-click menu. It writes just those quests, and optionally their text, the trader offers locked to them, and
  those locks, each as a file of its own; what is open is not changed.

## Version and update check

`data/version.txt` is the program's version. Help > Check for updates compares it with the file at `version_url`
(Settings file, `[updates]`), exactly as the old program does, and says "out of date" when they differ. Keep the two
equal for a released build, and change `version_url`'s path when the rebuild takes the old program's place in the repo
(it points at `src/data/version.txt` on the main branch now).

## Game data and building

The bundled game data (`data/database`), the base game's profile (`schema/vanilla_profile.json`) and the server's
models (`schema/server_models.json`) are SPT 4.1.6's. For a new SPT version, refresh all three (with SPT 4.1 the
database is `<game folder>/SPT_Runtime/SPT_Data/database`):

    python tools/bundle_database.py "<SPT_Data/database folder>" --languages en
    python tools/profile_samples.py "<SPT_Data/database folder>"
    ilspycmd -p -o <a new folder> "<game folder>/SPT_Runtime/SPTarkov.Server.Core.dll" -r "<game folder>/SPT_Runtime"
    python tools/extract_server_models.py <that folder> "SPTarkov.Server.Core.dll of SPT <version> (decompiled)"

(`ilspycmd`: `dotnet tool install -g ilspycmd`; a checkout of the server's source works too.) Then check
`data/locations.json` (map keys and ids) and `data/traders.json` against the new database, and run the tests: the
ones that check the base game read the bundled data.

    python tools/build.py        (needs pip install pyinstaller; build is untested so far)

## Test

    python -m pytest -q

The tests that check against the base game use the game data bundled in `data/database` (and one trader assort and every
trader's quest assort in `tests/fixtures`), so they run anywhere. One test reads a real game's maps
(`test_importing_a_real_map_finds_its_zones_and_floor`): it is skipped unless the environment variable `SPT_GAME` names
an SPT 4.1 game folder (the one with `EscapeFromTarkov_Data`).

## Layout

- `core/`: settings, file reading/writing, ids, game data lookup, the open-file model with undo. No Qt.
- `schema/`: what a quest, task, reward, text, assort and composite item are. The forms, the checks and the
  Schema Explorer are all made from this. No Qt.
- `ui/`: the window, the outline editor, the generated forms, dialogs.
  - `ui/view3d/`: the Zones tab's 3D view of a map (OpenGL), its camera and the handles of the zone being edited.
  - `ui/designer/`: Qt Designer files (`.ui`) for the fixed layouts: the main window (menus and tab bar), the Settings,
    About and Check for updates windows, the Quests, Locale, Trader and Composite items tabs, Find IDs and its picker
    window, and the Schema Explorer (both pages).
  - `ui/compiled/`: those files compiled to Python (`ui_*.py`). Generated: don't edit them by hand.
- `cli/`: the command line (`python -m cli`), usable on other mods through project files: make and check quests from
  short JSON specs, import the game's maps, find places and buildings on them, make quest zones and package it all for
  WTT-CommonLib. Using it: `cli/README.md`; how it works: `cli/DEVELOPING.md`. `cli/server_check/` is a .NET program
  that loads a quests file with the SPT server's own code.
- `maps/`: the game's maps and quest zones (no Qt): the map import from the game's files (zones, the navmesh, the
  walls players bump into), quest zones and their checks (also used by the app's Problems list), places found by
  name (`maps/places.json`) and buildings.
- `tools/`: scripts that rebuild `schema/server_models.json` (from the server's C# source or a decompile of its DLL) and `schema/vanilla_profile.json`
  (from the base game's quests), and compile the Designer files.

## Changing a window's layout

Open the file in Qt Designer, save it, then compile and commit both files:

    pyside6-designer ui/designer/locale_tab.ui
    python tools/compile_ui.py

The compiled files are committed, so the program runs without compiling. A test fails if a compiled file is out of date
(`python tools/compile_ui.py --check` says which). Only the fixed parts of a window are in the `.ui` files: the quest,
task and reward forms are generated from `schema/`, and the Settings pages, lists and the item editors are filled in
by code.
The tabs along the top are the empty `page_*` pages in `main_window.ui` (the Schema Explorer's two in `explorer_tab.ui`):
rename, reorder or add a tooltip or icon to a page there, and the program puts that tab's real widget in its place.
A page needs a matching entry in the `fill_tabs(...)` call (`ui/main_window.py`, `ui/explorer_tab.py`), or the program
says so on start.
Widgets keep the names code uses (`search`, `table`, `note`, ...), so rename them in Designer only together with the code.
