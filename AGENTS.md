# SPT Trader Builder
This file is intended for AI agents to read, which gives them instructions on using this tool.

- To make, change, check or package quests, quest text, assort unlocks or quest zones, or to find a place on a map,
  use the command line in `src/cli` (`python -m cli` from `src`) rather than editing the JSON by hand: it fills in ids
  and defaults, resolves names and runs the app's checks. Read `src/cli/README.md` first.
- Item spawns, the base game's loot, trader offers outside quest rewards and composite items have no commands yet
  (`src/cli/README.md`, "The commands"): say so rather than editing those files by hand, unless asked to.
- To change the program itself (the window, the quest schema and checks, files, settings, the build), read
  `src/DEVELOPING.md` first.
- To change the command line, the map import, the place and building finding, the zone or item spawn checks, the
  base game's loot or the Zones tab's 3D view, read `src/cli/DEVELOPING.md` first.
