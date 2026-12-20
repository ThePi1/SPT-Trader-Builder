# SPT Trader Builder

Build quests, quest text and trader offers for SPT mods.

<img width="1093" height="725" alt="image" src="https://github.com/user-attachments/assets/aefd4e70-f978-4119-875a-197bc7f835aa" />


## What it does

- Make quests, with their conditions and rewards
- Write the quest text (names, descriptions, messages)
- Build what a trader sells, and lock items behind quests
- Warn you about mistakes as you work
- Open and combine files from other mods

## Get it

1. Download the latest release from the [Releases page](https://github.com/ThePi1/SPT-Trader-Builder/releases) and unzip it.
2. Run `SPTTraderBuilder.exe`.

The included game data is from SPT 4.1.6 (EFT 0.16.9.5). For another SPT version, point **Settings > SPT database folder**
at that version's `SPT_Data/database` folder.

To run from source:
```
pip install -r requirements.txt
# then:
python .\src\main.py (win)
python ./src/main.py (mac/linux)
```
## Quick start

1. Click **Add > New quest** and fill in the form on the right.
2. Select the quest and click **Add** to give it conditions and rewards.
3. Open the **Locale** tab to write the quest's name and description. **Add all missing fields** creates the empty entries for you.
4. Choose **File > Quests > Save as...** to save the quest file.

The **Problems** list at the bottom left tells you what still needs fixing. Click it to open it, and click a problem to jump to it.

## Sections

- **Quests**: your quests, with their conditions and rewards. Use the search box to find a quest by name, and the **+** and **−** buttons to open or close everything. The **▲** and **▼** buttons (or Alt+Up and Alt+Down) move the selected quests, conditions or rewards up and down: the order of the quests in the file is the order the game shows them.
- **Locale**: the text the game shows for your quests.
- **Trader**: what a trader sells, at what price and trader level, and which quest unlocks each item. Pick the trader at the top so quest unlocks can be added (opening or importing a trader assort asks which trader it is for and fills this in; changing a trader that is set asks first). The item in a quest's **Assort unlock** reward is only a preview of the offer: what the trader really sells is the offer in the trader assort file, linked to the quest through the quest assort file. The program shows whether the two agree, and can bring the preview up to date.
- **Item Presets**: items made of parts, like a gun with its mods. Save one once and reuse it in rewards and trader offers. The game's own items are listed too: you can look at them, and make your own copy to change.
- **Quest Graph**: every quest the program knows (the ones open in the Quests tab, the ones in your reference files, and the base game's) drawn as a flowchart of which quest needs which. Colour is the trader; a thick border is your own quest, dashed is a reference file, thin is the base game. Zoom with the wheel and drag to move around; click a quest to follow its chain and read about it, or choose **Before/after selected quest** to see just its neighbours. Double-click one of your quests to open it. It only shows quests: nothing is changed from here.
- **Zones**: the quest zones on a 3D view of the game's maps. Click **Import maps** once (it reads them from your game folder; nothing in the game is changed). After a game update, click **Reimport maps**: a notice above the map says when the maps are from another version of the game than yours (the game your SPT database is in, else the one they came from). The game's zones and your reference files' zones are shown; your own are in a quest zone file (WTT-CommonLib's CustomQuestZones) that you open or start here. Click **Place a new zone**, then click the floor; drag the box to move it, and its handles to size, lift and turn it (Shift snaps). Each zone is checked as you change it, and the dots under it show where a player can reach it from the floor. The slider at the right of the view hides everything above a height, to look inside a building: drag it down and it stops at each storey of the building in the middle of the view (Shift to stop anywhere; the wheel and arrow keys go a storey at a time, a double-click shows everything again). The walls it cuts through are drawn solid, like a floor plan. Left-drag turns the view, right-drag moves it, the wheel zooms, T looks straight down.
  - **Item spawns** (the page beside the zones' on the right): items your mod puts on a map, in an item spawn file (WTT-CommonLib's CustomLootspawns). The file's folder says how they spawn: one in `db/CustomLootspawns/CustomSpawnpointsForced` spawns every raid (as quest items do), one in `CustomSpawnpoints` is loose loot, which spawns by chance unless **Every raid** is ticked. Click **Place a new item spawn**, choose the item (the next ones get the same item until you choose another), then click where it goes: it is put just above the spot and falls onto it when the raid starts (untick **Enable gravity** to keep it exactly where it is). Each spawn is a dot named by its item; drag it to move it, its handles to lift and turn it. The checks say whether it lies on a floor, whether WTT will find its map, when two spawns are at one place (WTT keeps only one), when a quest item would only come by chance, and, with your SPT install's files (see Loot), when the game already has a spawn at that very place and in how many raids a spawn that comes by chance is there. The item spawn files among your reference files are shown too, read only (**Copy as a new spawn** puts one in your file).
  - **Loot** (the third page): where the base game's loot is, and how likely it is in a raid. Every spot is a dot: loose loot (circles, from blue for rarely there to yellow for often), containers (orange squares) and quest items (pink circles); faint dots are behind a wall or floor. Click one to see everything that can spawn there with its chance, or type an item's name to see only the spots that can have it, with the likeliest listed. **Copy as new item spawn** starts a spawn of your own at that spot. The numbers come from your SPT install's files: the `SPT_Data/database` folder in Settings, else the game folder your maps were imported from. They follow how the SPT server fills a raid (outside the Christmas and Halloween events), so a server with loot mods differs. If your server uses other loot multipliers than SPT's files say, enter them in **Settings > Loot** (a map's loose loot and container multipliers; an empty box keeps SPT's). Maps imported by an older version of the program don't have the containers: click **Reimport maps** if the page says so.
- **ID Lookup**: search for items, quests, traders and more, and copy their ids.
- **References** (the last part of the bar along the bottom): other files that you only want to look things up in, such as another mod's quests, items or trader. They are never edited, saved or merged, but their names show up and their ids can be found in Find IDs and the Find windows. Add them from **File > References** (files, or **Add a reference folder** for every reference file in a folder and the folders inside it, such as another mod's `db` folder), by dragging files in and choosing **Use as references only**, or in the Manage window. A reference file that you also open for editing (in a tab, or as the Zones tab's zone or item spawn file) is left out while it is open, so the copy you are changing is the one that counts; the Manage window marks it "(open)".
- **Schema**: shows what each kind of condition and reward is made of, and can check any file for mistakes.

## Your files

The program works with four kinds of file. The bar along the bottom shows each one, how many entries it has, and whether it is saved:

- **Quests**: the quests themselves
- **Locale**: the text for the quests
- **Trader assort**: what a trader sells
- **Quest assort**: which quest unlocks which trader offer

For each kind, use the menu under **File**, or click its section in the bottom bar:

- **Open** replaces what you have with a file. **Save** then writes back to that file.
- **Import** adds a file to what you have. You can import several files at once, or drag files or a folder onto the window. A window shows what will be added and what clashes (for example, the same quest in two files) before anything changes, and you choose whether to keep yours, use the imported one, or keep both. Locale files only bring in the text of your quests unless you tick the box for all of it.
- **Export** saves just some of your quests. Select them (Ctrl-click for several), then use **File > Quests > Export selected quests...** or right-click. It can include their text and trader offers too.
- **New (empty)** starts that kind of file again.

A `*` after the program's name in the title bar means something is not saved. Undo and redo are in the **Edit** menu (Ctrl+Z and Ctrl+Y).

## Using your files in SPT

The files are built to be compatible with vanilla SPT - but you will need to create a mod itself to load new traders and use these files. Then, load the quests and quest locales in some way - the easiest way is to use WTT-CommonLib. See https://github.com/WelcomeToThursday/WTT-CommonLib for more details.

The assumption is that if you're here, you probably know how to use these files - but more detail is planned to be added on this later.

## Command line

Quests can also be made and checked from the command line, from short JSON descriptions, and quest zones can be placed
using the game's own maps (find a place or building by name, cover it with a zone). See
[src/cli/README.md](src/cli/README.md).

## Settings

Open **Settings > Settings...** to change:

- **SPT database folder**: point this at your own `SPT_Data/database` folder to use your game's files, and to see names in another language. It is only read, never changed.
- **Language for names**: only English is included. Other languages need the folder above.
- **New quests**: the icon, side and trader new quests start with.
- **Always ask for a file name when saving**: by default, Save writes to the file you opened.
- **Draw the 3D map without the graphics card**: for a PC where the Zones tab's map stays black or the program closes when it opens. Drawing is slower.
- **Enable debug options**: adds a **Debug** menu next to Help. Its two tools save a new, cleaned-up trader assort file or quest assort file made only from what the program knows (the open assort's offers; the links to known offers and quests). Nothing you have open is changed.
- **Load last files on open**: when the program starts, open the quest, locale, trader assort and quest assort files that were open when you last closed it. It asks the same questions as File > Open, such as which trader an assort is for. Imported files are not reopened. On unless you turn it off.
- **Copy locale into every language file**: when you save the locale, also add your quests' text to the other languages' files in the same folder.

Restart the program after changing the folder or the language.

## Updates and help

- **Help > Check for updates** tells you if there is a newer release.
- Found a problem or have an idea? [Open an issue](https://github.com/ThePi1/SPT-Trader-Builder/issues). If something goes wrong, turn on **Write a detailed log** in Settings and attach the `spt_trader_builder.log` file that appears next to the program.

When you update, keep a copy of `data/settings.ini` (your settings), `data/my_items.json` (your saved item presets) and `data/references.json` (your list of reference files) before you replace the old folder, then put them back.

## Build

To build the program yourself (Windows), run these from the main folder of the repository:

```
pip install -r requirements.txt
cd src
python tools/build.py
```

The finished program is in `src/dist/SPTTraderBuilder/`. That folder holds `SPTTraderBuilder.exe`, the `lib` folder (the program needs it to run), the `data` folder and `LICENSE`. Your own files stay out of it: its `data/settings.ini` has every setting at its default (only the comments of your `src/data/settings.ini` go with it), and your saved items, reference list and imported maps aren't copied. To make a release, zip the whole `SPTTraderBuilder` folder.

To check everything first, run `python -m pytest -q tests` from the `src` folder.

To refresh the included game data from a newer SPT before building, run this once from the `src` folder (with SPT 4.1
the folder is `SPT_Runtime\SPT_Data\database` in the game folder; `src/README.md` lists the other files to refresh):

```
python tools/bundle_database.py "C:\path\to\SPT_Runtime\SPT_Data\database"
```

## Credits and license

The program's own code is under the MIT License. It also includes game data from [Single Player Tarkov](https://github.com/SP-Tushonka/server-csharp) (SPT, Single Player Tushonka since August 2026), which is licensed under CC BY-NC-SA 4.0. The SPT Trader Builder Team is not associated with the SPT project. See [LICENSE](LICENSE) for the full details.
