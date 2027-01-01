# Developer notes: the program

***This was created quickly with AI and has not been rewritten for clarity yet, so pardon the dense language.***

How the program is put together and where to make a change. For the command line, the map import, quest zones, item
spawns, the base game's loot and the Zones tab's 3D view, see [cli/DEVELOPING.md](cli/DEVELOPING.md).

Run from this folder (`src`) with Python 3.11 and `pip install -r requirements.txt`: `python main.py` for the window,
`python -m cli` for the command line, `python -m pytest -q tests` for the tests.

## Layout

| Folder | What it holds |
| --- | --- |
| `core/` | No Qt. Files and the data in them: `documents` (an open file with undo), `jsonio`, `settings`, `paths`, `ids`, `gamedata` (the SPT database), `references`, `lookup` (finding ids by name), `merge` (importing), `export`, `library` (saved composite items), `questgraph` and `graphlayout`, `locale_copy`, `last_files`, `log`. |
| `schema/` | No Qt. What a quest, condition, reward, locale entry and assort are (`fields`, `quest`, `tasks`, `subtasks`, `rewards`, `locale`, `assort`, `registry`), the dropdown lists (`choices`), and the checks (`validate`, `server`, `issues`). The forms, the checks, the Schema tab and the command line's specs are all made from this. |
| `ui/` | The window: `main_window` (menus, tabs, opening and saving), one module per tab, the forms (`forms`, `parts_editor`, `text_panels`), the Problems list, dialogs. `ui/view3d/` is the Zones tab's 3D view. |
| `ui/designer/`, `ui/compiled/` | Qt Designer files for the fixed layouts, and the Python made from them (`ui_*.py`, generated: never edit). |
| `maps/` | No Qt. The game's maps, quest zones, item spawns and loot (see `cli/DEVELOPING.md`). |
| `cli/` | The command line (see `cli/README.md` and `cli/DEVELOPING.md`). |
| `tools/` | Scripts run by hand: `build.py`, `compile_ui.py`, `bundle_database.py`, `profile_samples.py`, `extract_server_models.py`. |
| `data/` | The program's own files. Shipped: `games/<version>/` (all that differs between SPT versions: see "SPT versions"), `choices.json`, `version.txt`, `icon.ico`, and `settings.ini` (the build writes it
with every setting at its default). Kept per computer and git-ignored: `my_items.json`, `references.json`, `last_files.json`, `maps/`. |
| `tests/` | pytest. `conftest.py` holds the shared fixtures. |

Imports go one way: `ui` and `cli` use `core`, `schema` and `maps`; `core` and `schema` use each other (merging,
exporting and the references need the schema); none of `core`, `schema` or `maps` imports `ui` or Qt. `cli/render.py` and `zones edit` are the exceptions
(`cli/DEVELOPING.md` says why). Keep anything that isn't drawing out of `ui/`, so the command line and the tests can
use it.

## SPT versions

The program makes files for one SPT version at a time. `core/versions.py` knows the versions (`KEYS`, oldest first) and
which is current; `versions.use` sets it in two places only, where the program starts: `main.open_window` and the command
line's `Workspace` (and its commands about a folder rather than a project). Everything else asks `versions.current()`.

- **What differs as data** is in `data/games/<version>/`: `database/` (the bundled game data), `traders.json`,
  `server_models.json`, `vanilla_profile.json` and `game.json` (written by hand: the maps with their ids, the server's
  names and scenes; event items; how loot is drawn; dropdown values that version added). Read it through a function with
  `@versions.per_version`, never into a module-level constant: that would keep the first version's.
- **What differs in quests** is marked where it is described: `since` and `until` on a `Field` or a `Spec`, and `other` for
  the key that holds the same in the other versions (`zoneId`, `zoneIds`). `schema/registry.py` gives the specs as the
  current version has them, so always ask it, not `tasks.TASKS` and the like.
- **Moving quests between versions** is `schema/convert.py` (Edit > Convert quests, `quest convert`), driven by the same
  marks and the server's required keys. The checks report a key or kind only another version has as an error.
- **Names and text**: SPT 5.0's quests have no `QuestName` and carry their text in `localization`. `core/questtext.py`
  has `quest_label` (use it instead of reading `QuestName`) and takes the text out; `GameData.locale` has it with the
  rest. `QuestName` stays this program's own name for a quest: the 5.0 server ignores it.
- **Changing the version** in Settings closes the window and opens a new one (`MainWindow.reopen`, `main.main`): all it
  shows was made for one version.

To add a version: its key in `KEYS`, its folder ("After a game update" in `cli/DEVELOPING.md` makes most of it), then run the
tests: those with the `version` fixture run for every version and say what the schema lacks.

## How the pieces fit

- **Files are Documents.** Each open file (quests, locale, trader assort, quest assort, and the Zones tab's zone and
  item spawn files) is a `core.documents.Document`: a working copy of the JSON, a changed flag and an undo list. Every
  edit goes through `change`, `set_value` or `watch` / `touch`, so it can be undone, and `coalesce` makes typing in
  one field a single step. Keys the program doesn't know stay untouched. The main window counts every Document for the
  title's `*`, undo and redo, and asking to save on close.
- **The four main files** are `KINDS` in `ui/main_window.py`, each with its File menu, a segment in the bottom bar
  (`ui/files_strip.py`) and Open, Import, Save, Save as and New. Import goes through `core.merge` (nothing changes
  until the import window is accepted); export goes through `core.export`.
- **The schema drives the forms.** A `Spec` (`schema/fields.py`) is one kind of thing (a Kills subtask, an Experience
  reward): its `Field`s (key, label, kind, default, choices, `advanced` for "More", `required`, `help`) and its `base`
  (a new item, every key in the order it is written). `schema/registry.py` finds the spec for any item, and makes new
  ones (`new_item`). `ui/forms.py` builds one control per field; a control writes only when the user changes it, so
  values it can't show survive.
- **Checks.** `schema/validate.py` gives `Issue`s (`schema/issues.py`: level, path, message). An **error** is something
  SPT can't load or the game can't use; a **warning** is something unlike the base game. Three sources feed it: the
  specs (required keys, choices, types), the server's own models (`schema/server.py` with `server_models.json`: what
  the SPT server can deserialize) and the base game's profile (`vanilla_profile.json`: which keys and values the base
  game's quests use). The zone checks come from `maps.zones`. The Problems list (`ui/problems.py`) shows the result of
  `validate_quests`, run by `QuestOutline.check_soon` after each change; the command line's `check` reports the same
  issues.
- **Names.** `core.gamedata.GameData` reads the SPT database chosen in Settings, else the copy in `data/games/<version>/database`.
  `core.references` adds files that are only read (another mod's quests, custom items, trader files, zone and spawn
  files) so their ids have names; a reference that is also open for editing is left out while it is open.
  `core.lookup` puts it all in one search (ID Lookup, the pickers, the command line's `find`).
- **Tabs** are empty `page_*` pages in `ui/designer/main_window.ui`; `fill_tabs` (`ui/tabs.py`) swaps the real widget
  in, from the dict in `MainWindow.__init__`. The Schema tab's two pages work the same way (`explorer_tab.ui`).

## Adding to it

**A condition, subtask or reward kind**, or a field of one:

1. Add a `Spec` with `_add(...)` in `schema/tasks.py`, `subtasks.py` or `rewards.py` (or a `Field` to an existing
   one). Copy the base from a base-game quest that uses the kind: `python -m cli usage task <Kind>` shows how the base
   game fills each field. Write a one-sentence `note`, and mark it `since` the SPT
   version it came with if older ones lack it (`vanilla_timing_use` is filled in from the version's profile).
2. The form, the Add menu, the Schema tab, the checks and the command line's specs (`kinds`, `quest add`) pick it up
   from the spec. Write a summary function if the outline should say more than the label.
3. `tests/test_schema_new_items.py` runs over every kind: a new item must have no errors (`test_new_task_is_valid`)
   and only keys the base game uses (`test_new_task_has_only_keys_the_base_game_uses`); `test_new_subtask_is_valid_and_vanilla_like` and
   `test_new_reward_is_valid_and_vanilla_like` do both for the others. If a
   base-game quest uses the kind, `test_every_vanilla_task_is_a_known_kind` and
   `test_vanilla_timing_use_is_exactly_what_the_base_quests_do` (`tests/test_schema_vanilla.py`) check it, and the
   command line's round trip (`test_every_vanilla_quest_is_described_and_built_again_unchanged`) must still pass.
4. A key that nothing in the game or server reads (as `isHidden` and `isKey` turned out to be) gets no field: keep it
   in the base with a comment saying why, and warn in `validate` if it's set to something that misleads.

**A check**: add it to `schema/validate.py` next to the checks of the same thing (`_check_task`, `_check_reward`, ...),
returning `Issue`s with the path of the key it is about, so a click in the Problems list lands on it. Make it an error
only when SPT or the game would fail, and say in the message what to do. Test it with a small quest made in the test,
and keep `test_vanilla_quests_have_no_errors` and `test_vanilla_quests_only_have_the_known_oddities` passing: the base
game's own quests are the baseline.

**A tab or dialog**: draw its fixed layout in Qt Designer (`pyside6-designer ui/designer/<name>.ui`), compile with
`python tools/compile_ui.py` and commit both files; `test_compiled_ui.py` fails while a compiled file is out of date.
For a tab, add an empty `page_<name>` page in `main_window.ui` and its widget to the `fill_tabs` dict in
`MainWindow.__init__` (`fill_tabs` raises an error on start when the pages and the dict differ). Keep the widget names code uses; rename
them only together with the code. Forms, lists and the Settings pages are filled in by code, not Designer.

**A setting**: add a `Setting(section, key, kind, default)` to `SETTINGS` in `core/settings.py` (kinds: `bool`,
`int`, `text`, `path`, `url`, `multipliers`), then its tab in `_TABS`, its label in `_LABELS` and its tooltip in
`_TIPS` in `ui/dialogs.py`; the control is made from the kind. `Settings.save` rewrites only changed lines, and the
build ships every setting at its default (`default_ini_text`). Test what it changes in `tests/test_ui_settings_effects.py`.

**A reference file kind**: a constant and its detection in `core/references.py`, then what it adds to the lookups.
`tests/test_references.py` covers the others.

**A file type of its own** (like the zone and item spawn files): hold it in a `Document`, give the main window the
Document so undo, the title's `*` and saving on close count it (as `ZonesTab` does), and leave it out of the
references while it is open (`References.set_open`).

## Tests

- `python -m pytest -q tests` from `src`. A test runs for SPT 4.1, unless it uses the `version` fixture (once for every
  version) or `spt5`. The base game's quests and text come from `data/games`; Mechanic's assort
  and every trader's quest assort are fixtures (`tests/fixtures`), as the bundle has no trader folders.
- `conftest.py` keeps every test away from this computer's files: the reference list, the last open files and the
  imported maps point at empty temp folders. A test that needs a map writes a small one.
- Window tests make real widgets offscreen. One test reads a real game's maps and is skipped unless `SPT_GAME` names an
  SPT game folder (4.1 or 5.0).

## Version, build and release

- `data/version.txt` is the program's version. Help > Check for updates (`ui/updates.py`, on a worker thread)
  compares it with the file at the `version_url` setting, which points at this file on `main`. Keep it equal to the
  released build.
- `python tools/build.py` (needs `pip install pyinstaller`) makes `dist/SPTTraderBuilder/`: the program, a `lib/`
  folder, `data/` with the default settings and the bundled game data, and `LICENSE`. Your own files in `data/` stay
  out. Zip the folder for a release.
- The `.exe` gets a version resource (Properties > Details: name, version, maker) made from `data/version.txt` and
  LICENSE's copyright line (`version_info_text` in `tools/build.py`).
- Build with a PyInstaller bootloader you compiled yourself, not the one in PyInstaller's wheel. Much malware is packed
  with PyInstaller too, so some antivirus engines' machine learning flags programs that carry the stock bootloader.
  With Visual Studio Build Tools (C++) installed:
  1. Download the source of the PyInstaller version you have (`pyinstaller-X.Y.Z.tar.gz` from PyPI) and unpack it.
  2. In its `bootloader` folder, run `python ./waf all --target-arch=64bit`. It writes `run.exe`, `runw.exe`,
     `run_d.exe` and `runw_d.exe` to the source's `PyInstaller/bootloader/Windows-64bit-intel/`.
  3. Copy those four over the ones in your environment's `site-packages/PyInstaller/bootloader/Windows-64bit-intel/`.

  Installing or upgrading PyInstaller puts the stock bootloader back, so do this again afterwards.
- After an SPT update, refresh the bundled game data, the base game's profile and the server's models: see "After a
  game update" in `cli/DEVELOPING.md`.
