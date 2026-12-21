# SPT Trader Builder
This file is intended for AI agents to read, which gives them instructions on using this tool.

- To make, change, check or package quests, quest text, assort unlocks, trader offers, quest zones, item spawns or
  composite items, to find a place on a map, or to read the base game's loot, use the command line in `src/cli`
  (`python -m cli` from `src`) rather than editing the JSON by hand: it fills in ids and defaults, resolves names and
  runs the app's checks. Read `src/cli/README.md` first.
- To change the program itself (the window, the quest schema and checks, files, settings, the build), read
  `src/DEVELOPING.md` first.
- To change the command line, the map import, the place and building finding, the zone or item spawn checks, the
  base game's loot or the Zones tab's 3D view, read `src/cli/DEVELOPING.md` first.
