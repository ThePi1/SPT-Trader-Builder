# SPT Trader Builder

Build quests, traders, zones, items, and more.
<img width="1101" height="930" alt="image" src="https://github.com/user-attachments/assets/a30e842d-d20d-4bc4-ab50-5781aa58e714" />


## What can it do?

- Manage quests, import/export them for use in a mod
- Manage trader inventories (assorts) and link quest unlocks
- Manage zones and loot in 3D using imported in-game map files
- View your quests as a graph to visualize quest flow and spot any mistakes / issues
- View and create new item presets, and use them for your quests and traders
- Track and audit issues as they come up
- Explore and search ids for open files and view quest JSON schema

## Quick Start

1. Download the latest release from the [Releases page](https://github.com/ThePi1/SPT-Trader-Builder/releases) and unzip it.
2. Run `SPTTraderBuilder.exe`.

To run from source:
```
pip install -r requirements.txt
# then:
python .\src\main.py (win)
python ./src/main.py (mac/linux)
```

## Creating your first quest
1. Click **Add > New quest** and fill in the form on the right.
2. Select the quest and click **Add** to give it conditions and rewards.
3. Open the **Locale** tab to write the quest's name and description. **Add all missing fields** creates the empty entries for you, where applicable.
4. Choose **File > Quests > Save as...** to save the quest file.

Take note of the **Problems** list at the bottom left. Click on any issue to jump to it.

## Note for Mod Authors
This program creates files that (where applicable) mirror SPT's data format. However, for most of these files to be practically used, custom code (either a library mod like WTT-CommonLib, or your own mod) is typically required to load these files.

We chose to check against [WTT-CommonLib](https://github.com/WelcomeToThursday/WTT-CommonLib) because it's the most up-to-date and popular. Other quest loaders such as VCQL have also been used in the past.

As a result, in a few places we specifically check formatting against WTT-CommonLib's conventions and file / folder formatting expectations.

For more information on loading quest/traders or creating mods, see the links below:

[WTT-CommonLib README](https://github.com/WelcomeToThursday/WTT-CommonLib/blob/main/README.md)
<br>
[SPT client modding guide](https://wiki.sp-tushonka.com/modding/tutorials/Client_Modding_Quick_Guide)
<br>
[SPT server mod examples](https://github.com/SP-Tushonka/server-mod-examples)

## Game files
SPT and WTT-CommonLib use a variety of file types and data formats. This program reads and/or writes these types of files:

| Type | Usage |
|---|---|
| Quests | Read/write |
| Locale | Read/write |
| Trader assort | Read/write |
| Quest assort | Read/write |
| Quest zones (WTT-CommonLib `CustomQuestZones`) | Read/write |
| Item spawns (WTT-CommonLib `CustomLootspawns`) | Read/write |
| SPT database (misc JSON files) | Read only |
| SPT map files | Read only |

Game data is included from SPT 5.0.0 (EFT 1.3.5) and SPT 4.1.6 (EFT 0.16.9.5), but you can use any copy you like, configurable in the Settings menu.

## SPT versions
Files for SPT 5.0 and 4.1 differ in places, so the program works for one version at a time. The bottom right corner of the window says which.
- Change it in **Settings > Game data > Game version**. **Automatic** uses the version of your SPT database folder, or the newest if none is set.
- To move quests to another version, open them, set that version and choose **Edit > Convert quests**. For example, quests made for 4.1 often lack keys that the 5.0 server requires.
- Imported maps are kept for each version.

## Command line

Quests can also be made and checked from the command line, from short JSON descriptions, and quest zones can be placed using the game's own maps. See [src/cli/README.md](src/cli/README.md).

## Updates and help

- **Help > Check for updates**
- Found a problem or have an idea? [Open an issue](https://github.com/ThePi1/SPT-Trader-Builder/issues). If you can replicate the issue - turn on **Enable detailed logging** in Settings and attach the `spt_trader_builder.log` file that appears next to the program.

## Build

To build the program yourself (Windows), run this from the main folder of the repository:

```
pip install -r requirements.txt
cd src
python tools/build.py
```

The finished program is in `src/dist/SPTTraderBuilder/`. To make a release, zip the whole `SPTTraderBuilder` folder.

To check everything first, run `python -m pytest -q tests` from the `src` folder.

To refresh the included game data from a newer SPT before building, run this once from the `src` folder (it goes with the data of the SPT version it is from):

```
python tools/bundle_database.py "C:\path\to\SPT_Runtime\SPT_Data\database"
```

## AI use disclosure
This program was developed with the use of AI, mostly Anthropic's Claude.

Care was taken to reformat or rewrite anything unclear or unfit for public release.<br>(Significant de-slop efforts have been undertaken.)

Still, please submit a GitHub issue if anything is incorrect or not working correctly.

## Credits and license

The program's own code is under the MIT License. It also includes game data from [SPT](https://github.com/SP-Tushonka/server-csharp), which is licensed under CC BY-NC-SA 4.0.
<br>The SPT Trader Builder Team is not associated with the SPT project. See [LICENSE](LICENSE) for the full details.

Quests or files created with this tool need no notice, credit, or license included.
