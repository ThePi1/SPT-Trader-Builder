# Command line

***This was created quickly with AI and has not been rewritten for clarity yet, so pardon the dense language.***

Make, change and check quests and quest zones without the window, using the same schema and checks as the app.
Run from this repository's `src` folder (Python 3.11 with the packages in `src/requirements.txt`; PySide6 draws the
map pictures, and `check --server` needs the .NET SDK):

    python -m cli [--project FILE] [--game-version 5.0|4.1] [--maps FOLDER] <command> ...

Every command prints JSON. A failed command prints `{"error": ...}` (and `"problems"` for a spec) and exits with 1.
Commands that change files are a **dry run** unless given `--write`: run once to see the result and the problems, then
again with `--write`. `python -m cli <command> --help` lists each command's options; this file covers what `--help`
can't. How it works inside, and what to do after a game update: [DEVELOPING.md](DEVELOPING.md).

## SPT versions

Quests for SPT 5.0 and 4.1 differ, so every command works for one version: `--game-version`, else the project's
`"version"`, else that of its `database` or `game`, else the app's setting. `project show` says which and why.

- `quest convert` makes a project's quests fit its version: keys the server needs that they lack, keys that were renamed,
  and text the quests carry themselves (it goes in the locale). A dry run until `--write`; it lists what it changes.
- A place to plant or mark is `zoneIds` (a list) in 5.0 and `zoneId` in 4.1; the game only reads its own. A spec can use
  either: it is written as the version has it. `check` reports the wrong one as an error.
- `kinds` lists what the version has. 5.0 adds the conditions HasItem, CompletableItem, LocationTrigger, SearchAndDestroy
  and PrestigeLevel, the rewards GlobalVariable, LocationUnlock, TraderDialogueUnlock and Tarcoin, and an `autostart`
  list of conditions beside `start`, `finish` and `fail`.

## The project file

The files to work on are named in a project file (`--project`, or the `TB_PROJECT` environment variable). Paths are
relative to it:

```json
{
	"quests": "db/CustomQuests/x/Quests/quests.json",
	"locale": "db/CustomQuests/x/Locales/en.json",
	"assort": "data/assort.json",
	"questassort": "db/CustomQuests/x/QuestAssort/questassort.json",
	"trader": "Prapor",
	"zones": "db/CustomQuestZones/new_zones.json",
	"zone_files": ["db/CustomQuestZones"],
	"spawns": "db/CustomLootspawns/CustomSpawnpointsForced/spawns.json",
	"questside": "db/CustomQuests/QuestSideData.json",
	"questtime": "db/CustomQuests/QuestTimeData.json",
	"images": "db/CustomQuests/x/Images",
	"references": ["db/CustomItems", "db/CustomQuests/y/Quests/quests.json"],
	"version": "5.0",
	"language": "en",
	"game": "<game folder>"
}
```

Only `quests` and `locale` are needed; a missing file is made when written. `assort` and `questassort` are needed for
assort unlocks and the `offers` commands (`assort` is the trader's own assort.json for a mod's trader, or a file of new
offers for a base-game trader). `zones` is the file `zones make --write` adds to; `zone_files` (files or folders) are read for checks.
`spawns` is the item spawn file (WTT-CommonLib's CustomLootspawns) the `spawns` commands and `zones edit` change; its
folder says how its spawns come (`CustomSpawnpointsForced`: every raid; `CustomSpawnpoints`: as loose loot).
`questside` and `questtime` are WTT-CommonLib's faction-only and date files, which a spec's `onlyFor` and `dates` change;
`images` is the folder (or a list of them) with the quests' image files, which `package` copies.
`references` are files and folders whose ids are looked up too, so their names work in specs and `find`: other
traders' quests and text, item templates, WTT `CustomItems` files, trader `base.json` files, assorts, zone files.
`version` is the SPT version the files are for (`5.0` or `4.1`; see [SPT versions](#spt-versions)). `game` is the game's folder: `maps import` reads it, names are looked up in its SPT database
(`SPT_Runtime/SPT_Data/database`, or give `"database"`), and `check --server` uses its `SPT_Runtime` (or give `"spt"`).

What isn't in the project file comes from the app's own settings (`data/settings.ini`: database folder, language,
new-quest icon and side) and reference list (`data/references.json`), as in the window; with neither, names come from
the copy of that SPT version's database bundled with the program. `project show` says what a project uses. Done when it
names the database and references you expect.

## Using it on another project

The tool stays in this repository; another project only needs project files pointing at its own files.

1. **Write the project files**: `python -m cli project init --mod <the mod's folder> --out <folder> --game <game folder>`
   finds the traders of a WTT-CommonLib mod (`db/CustomQuests/<trader id>/`), and for each one its quests, text and
   quest locks, the mod's zone folder, item spawn file, quest side and date files and the trader's quest images, its
   trader file and assort (a `*base.json` with the trader's id, and the `*assort.json` beside it), and makes the other traders' quests, the mod's custom items and trader files references.
   Read the plan, then add `--write`. Put the project files in the mod (`--out <mod>/questtools`, say) to keep paths
   relative to it; elsewhere they are absolute. `--trader <id>` starts a project for a trader with no quests yet.
2. **Check what it sees**: `TB_PROJECT=<project file> python -m cli project show`, then `quest list` and `check`. Done
   when `project show` names the database and references you expect and `check` reports what you know of (warnings
   about the base game's style are common in hand-written quests).
3. **Work as below**, one trader's project at a time. The maps import (`data/maps`) is shared by every project.

For the other project's agent, add to its `CLAUDE.md` or `AGENTS.md`:

```markdown
- To make, change or check quests, quest text or quest zones, use the SPT Trader Builder command line rather than
  editing the JSON by hand: from `<path to SPT-Trader-Builder>/src`, run
  `python -m cli --project <path to this mod>/questtools/project.<trader>.json <command>`.
  Read `<path to SPT-Trader-Builder>/src/cli/README.md` first.
```

## The commands

`<command> --help` gives each one's options.

| Command | What it does |
| --- | --- |
| `find` | Items, categories, traders, quests, maps, achievements, customization and composite items by name or id (`--kind`). |
| `kinds`, `usage` | The condition and reward kinds and their fields; how the base game's quests fill a field. |
| `quest list`, `show`, `add`, `update`, `remove` | The project's quests. `show` also reads base-game and reference quests; `remove --text` drops the quest's text too. |
| `check` | Every problem in the project's quests, text, assort, quest locks, quest side and date files, zone files and item spawn file (`--server`: with SPT's own code). |
| `project init`, `show` | Project files for a WTT-CommonLib mod; what a project uses. |
| `package` | The quests, text, quest locks, zones, item spawns and a base-game trader's new offers in WTT-CommonLib's folders. |
| `composites list`, `show`, `make`, `remove` | The app's saved composite items (its Composite items tab's file), which specs and offers use by name. |
| `offers list`, `add`, `change`, `remove` | The offers of the project's trader assort on their own: item, price or barter, level, stack, buy limit. |
| `maps import`, `list`, `verify` | Read the game's maps; what is imported; check them against the game's own quests and achievements. |
| `zones list`, `at`, `find`, `building`, `areas`, `objects`, `render` | Look at the maps: zones (`list --map --kind --source --near`), what is at a spot, places by name, buildings, pictures. |
| `zones make`, `check`, `edit` | Make a custom zone, check zone files, or open the 3D window. |
| `spawns list`, `check`, `make`, `change`, `remove` | The project's item spawns: put an item on a map, checked as the Zones tab checks it. |
| `loot map`, `item`, `spot` | The base game's loot (read only): a map's, where an item spawns with its real chance, what a spot or container holds. |

## Workflow for a new quest

1. **Model it on the base game.** `quest show "Bad Rep Evidence"` shows any base-game or reference quest as a spec
   (marked `"from"`; read-only). `usage` answers how the base game fills a field across all its quests, with quests
   that use each value: `usage subtask ExitStatus status`, `usage task CounterCreator steps` (which counter steps go
   together), `usage reward Item findInRaid --where money=true`. Copy the common value unless the quest needs another.
2. **Look up what you need**: `find "salewa" --kind item`, `find prapor --kind trader`, `kinds task` (condition kinds),
   `kinds task HandoverItem` (its fields, defaults and choices), `kinds shorthand`, `kinds reward`.
3. **Place its zones** (below), if it has any.
4. **Write a spec** (below) and dry-run it: `quest add spec.json` (`--show` also prints the quest JSON and the text it
   would write). Done when it reports no `"error"` and no `"problems"`: names are matched exactly, and an unclear one
   lists the candidates with their ids.
5. **Write it**: `quest add spec.json --write`, then `check --server`. Done when `check` reports 0 errors and every
   warning is fixed or is one you can explain (to the user, when you are working for one). `--server` also loads the
   saved files with the SPT server's own code (needs the .NET SDK); without an SPT install, run plain `check`.
6. **Change a quest**: `quest show <name or id> --out q.json`, edit it, `quest update q.json --write`. A shown spec builds
   back into exactly the same quest (all 558 base-game quests do), so only the edit changes. Use `--out` rather than a
   shell redirect, which can write the file in an encoding `quest update` can't read.
7. **Hand it over**: `package --out <mod folder> --write` writes the quests, their text, quest locks, the custom
   zones they use, their images, the side and date files, the item spawn file and a base-game trader's new offers in
   the folders WTT-CommonLib reads (`db/CustomQuests/<trader id>/...`, `db/CustomQuests/QuestSideData.json` and
   `QuestTimeData.json`, `db/CustomQuestZones`, `db/CustomLootspawns/<CustomSpawnpointsForced or CustomSpawnpoints>`,
   `db/CustomAssortSchemes`). It refuses while `check` has errors.

## Quest specs

A spec is a quest written the short way: names instead of ids, and only what differs from a new quest. A spec file
holds one spec, a list of them, or `{"quests": [...]}`; quests in one file can name each other (a `Quest` condition's
`target` can be another quest's `name` from the same file).

```json
{
	"name": "Supply run",
	"trader": "Prapor",
	"location": "Customs",
	"type": "Completion",
	"text": {"name": "Supply run", "description": "...", "successMessageText": "...", "failMessageText": "..."},
	"start": [{"kind": "Level", "value": 5}, {"kind": "Quest", "target": "Debut", "status": ["Completed"]}],
	"finish": [
		{"kind": "Visit", "ref": "found", "zone": "my_dorm_room", "text": "Find the room in the dorms"},
		{"kind": "PlaceBeacon", "ref": "marked", "after": "found", "zoneId": "my_dorm_mark", "text": "Mark the room"},
		{"kind": "Kill", "ref": "kills", "count": 5, "target": "Scavs", "distance": 50, "text": "Eliminate Scavs on Customs"},
		{"kind": "HandoverItem", "target": ["Bolts"], "value": 5, "onlyFoundInRaid": true, "text": "auto"},
		{"kind": "SurviveAndExtract", "after": ["marked", "kills"]}
	],
	"fail": [],
	"rewards": {
		"success": [
			{"kind": "Experience", "value": 8000},
			{"kind": "Item", "items": [{"item": "Roubles", "count": 50000}]},
			{"kind": "Item", "items": [{"item": "Bolts", "count": 2}]},
			{"kind": "TraderStanding", "target": "Prapor", "value": 0.03},
			{"kind": "AssortmentUnlock", "item": "Bolts", "price": 12000, "currency": "roubles", "loyaltyLevel": 2}
		],
		"started": []
	}
}
```

- **Quest keys**: `name` (the QuestName, for you; also the player-visible name until `text.name` is given), `trader`,
  `text` (the locale: `name`, `description`, `successMessageText`, `failMessageText`, `startedMessageText`, ...), the
  condition lists `start` / `finish` / `fail`, `rewards` with `success` / `started` / `fail`, and any of the quest's own
  JSON keys (`location`, `type`, `side`, `image`, `restartable`, ...: `kinds quest` lists them). `side` alone doesn't
  keep a quest from the other faction: `onlyFor` does (below).
- **Faction-only and dated quests**: `"onlyFor": "usec"` (or `"bear"`) puts the quest in WTT-CommonLib's
  `QuestSideData.json` (the project's `questside`), which keeps it from the other faction. `"dates": {"StartMonth": 12,
  "StartDay": 20, "EndMonth": 1, "EndDay": 5}` puts it in `QuestTimeData.json` (`questtime`): the quest is only loaded
  when the server starts within those days (a window ending before it starts spans the new year). An impossible date
  (31 April, 29 February) makes the server fail loading the trader's quests, so it is an error. `quest show` gives
  both back; `quest update` without them takes the quest out of those files, and `quest remove` does too.
- **Image**: `"image": "/files/quest/icon/<name>.png"`. A name that isn't a base-game quest's must be a file
  `<name>.png` (or .jpg, .jpeg, .bmp, .gif) in the project's `images` folder: `package` copies it to
  `db/CustomQuests/<trader>/Images`, where WTT-CommonLib serves it, and `check` warns about a missing one.
- **Conditions and rewards** have a `kind` and their JSON keys (`kinds task <Kind>`, `kinds subtask <Kind>`,
  `kinds reward <Kind>`). A `CounterCreator` holds its steps in `conditions` (subtask kinds). A condition's `text` is its
  locale line; `"auto"` writes it for FindItem, HandoverItem and Skill.
- **Shorthands** write the base game's fixed patterns (`kinds shorthand <Kind>` lists their keys):
  - `Visit` (`zone`): an Exploration counter with a VisitPlace step. The top-level VisitPlace kind doesn't work in SPT.
  - `Kill` (`count`, `target`, optional `zone`, `map`, and any Kills field such as `distance` or `weapon`): an
    Elimination counter with Kills, InZone and Location steps. `map` defaults to the quest's `location`.
  - `SurviveAndExtract` (optional `map`, `status`, `exit`): a Completion counter with ExitStatus (Survived and Transit,
    the base game's most common) and Location steps, with the base game's text.
- **ref and after**: any condition can have a `"ref"` name; `"after": "found"` (or a list) makes a condition show only
  once those are complete (its visibilityConditions), as the base game reveals the next step. Ids are made for you.
- **Values**: ids, or names. Items, traders and quests by exact name (any case; an item's short name works too);
  `find` shows the names. Maps by name (`Customs`) or key (`bigmap`). Choice fields take the value or its label
  (`"Scavs"` for `Savage`, `"Completed"` for quest status 4). A `{compareMethod, value}` field takes a number for "at
  least" (`"distance": 50`).
- **Item rewards**: `"items": [{"item": name, "count": n, "foundInRaid": bool}]` (one stack each; a count over the
  item's stack limit is fine, the server splits it), or `"composite": "<saved or vanilla composite item>"`, or raw
  `"parts"` with `"target"`. Found in raid defaults to the reward's `findInRaid`, which is false for a reward of only
  money (as the base game gives money) and true otherwise. The reward's `value` is worked out from the stacks.
- **Assort unlocks**: `"offer": "<offer id>"` unlocks an offer of the project's assort; `"item"` (or `"composite"`) with
  `"price"` and `"currency"` (or `"barter": [{"item", "count"}]`), optional `"loyaltyLevel"`, `"stack"`, `"buyLimit"`,
  makes the offer. Either way the quest lock is added to the questassort (success list: `success`, started list:
  `started`). The trader is `traderId`, else the project's `trader`.
- **Escape hatches**: `"extra": {...}` sets keys as given (anything the schema doesn't know); `"omit": [keys]` leaves
  out keys a new item would have. `quest show` uses both to describe odd quests exactly.
- **Ids**: give `"id"` to keep one (a quest, condition, reward or item entry); otherwise a new one is made.

## Maps and quest zones

Conditions point at zones by id: `PlaceBeacon` and `LeaveItemAtLocation` (`zoneIds`; `zoneId` in SPT 4.1), `VisitPlace` (`target`),
`InZone` (`zoneIds`, inside a CounterCreator), `LaunchFlare` (`target`). Custom zones are WTT-CommonLib
`CustomQuestZones` entries; `zones make` writes them.

`maps import [game folder]` reads the game client's scenes once (about two minutes) into `data/maps` (SPT 5.0's into `data/maps/5.0`): every map's
quest zones, its walkable floor (the bots' navigation mesh), the walls and floors players bump into (for the 3D view
and the floor checks), its areas, where its loot containers are (for the Zones tab's Loot page) and every named object. It stays on this
computer. Re-run it after a game update, then `maps verify <SPT_Data/database folder>`: every zone that version's own
quests and achievements use should be found (a few ids the game itself lacks are listed). Without an import, `check` can't tell a
misspelt zone id from a game one; `maps list` says what is imported and from which game version (`game_version`;
`game_now` when the project's game, else the one the map came from, has another version now).

What the client does with each zone kind (from its code), which `check` enforces:

- `visit` (ExperienceTrigger): VisitPlace; it also counts for InZone.
- `placeitem` (PlaceItemTrigger): PlaceBeacon, LeaveItemAtLocation. Never counts for InZone. Two overlapping
  placeitem zones confuse the game (it forgets the zone when the player leaves either).
- `botkillzone` (`trigger` in the game's own zones, and in `zones make --kind` and `zones list --kind`; a made zone is
  written as `botkillzone`): InZone, including kill counters.
- `flarezone`: LaunchFlare. The game's own flare zones don't count for InZone; WTT's custom ones do.
- `salvage` (WTT-CommonLib only): counts for InZone.
- A `Location` condition names maps by key (`bigmap`): a map's `_id` there never matches (an error in `check`).

Placing a zone with the mouse: `zones edit` opens a window (the app's Zones tab) with the maps in 3D. It changes the
project's zone file (`"zones"`, or `--file`): "Place a new zone", click the floor, then drag the box and its handles; the
checks below run as it changes. Its Item spawns page changes the project's item spawn file (`"spawns"`, or `--spawns`)
the same way. That is for people; an agent uses the commands below.

Placing a zone:

1. **Find the place by the name players use**: `zones find "White Knight"` (or `--map Reserve`). It searches the named
   places (`maps/places.json`), the map's areas (named after its scenes, often transliterated Russian: Obshezhitie is
   the Customs dorms) and its objects, trying the words the game uses instead ("knight" is horse, "dorms" is
   obshezhitie). Each result has a `"next"` command. Done when one result is the place you want; if none is, try
   `zones areas --map ...` and `zones objects --map ... "<part of a name>"`.
2. **A whole building**: `zones building --map Reserve --place "White Knight" --picture b.png` (or `--at x,z`) gives its
   outline and angle, its storeys (the floor map's, and storeys only its room names show, like a 2F bots never walk),
   its rooms, and a zone covering it all. Read the picture (the suggested zone is green). Then
   `zones make --map Reserve --id <id> --kind visit --at <x,z> --building` makes that zone. A storey far below the
   ground (a tunnel or bunker under the building) is left out and noted.
3. **A spot inside**: look at it with `zones render --map Reserve --at 87,-18 --radius 10 --floor -0.7 --out r.png` (the
   floor from above, dark low to light high; holes are walls and furniture; `--floor` keeps one storey, as the
   building's storeys give them). `zones at --map Reserve 87,-18` gives the floor heights and zones there. Then
   `zones make --map Reserve --id <id> --kind placeitem --at 87,-18,-0.7 --size 2.5,2.5,3 --yaw 15 --picture z.png
   --one-floor`: the zone is centred on the spot with its bottom 0.25 m below the floor (`x,z,y` picks the storey
   nearest y); give it the building's yaw. On stairs or a ramp add `--slope`: the bottom then follows the walk under
   the zone down to its lowest floor (without it, `notes` says when the floor runs below the zone). Read the picture
   and the `errors` / `warnings`, adjust, then add `--write`.
   Positions are Unity's: x east, z north, y up; `--yaw` turns clockwise from north. Give each zone an id no other zone
   uses. Coordinates may be negative (`--at -60,-20`).
4. **Check it**: `zones check --rooms` (or `check`). Done when the new zone has no errors, its `covers` lists the rooms
   and storeys it is meant to cover (and no others; `floor_range` for a slope), and the picture shows it where it was
   meant to be.

The floor map misses some places a player can reach (rooms bots never enter, upper floors, crate tops); the walls'
tops fill most of that in once the maps are imported with walls. Still, "no floor mapped" is a warning to check in
game, never an error: a few of the game's own zones are in such places.

## Item spawns

An item spawn puts an item on a map (a quest item to find, say). They are WTT-CommonLib `CustomLootspawns` entries in the
project's `spawns` file. A file in `CustomSpawnpointsForced` spawns its items every raid (spawns sharing a template Id
are alternatives: one of them a raid, by `--chance`); one in `CustomSpawnpoints` adds them to the map's loose loot,
drawn by `--chance` against the map's own spots (`--always` makes one come every raid).

1. **Find the spot** as for a zone (`zones find`, `zones at`, `zones render`).
2. **Make it**: `spawns make --map Customs --item "Bolts" --at 87,-18,-0.7`. The item goes 0.1 m above the floor nearest
   the height given (the lowest without one) and falls onto it; `--no-gravity` keeps it on the floor where put, and
   `--exact` takes the height as given (needed where the map isn't imported). `--yaw`, `--count`, `--alternative-of
   <spawn>`. Read the `errors`, `warnings` and `notes` (a loose one's chance in a raid, from the base game's loot when
   an SPT install is known: the project's `game` or `database`, or the app's settings), then add `--write`.
3. **Check them**: `spawns check` (or `check`). Done when it reports no errors. A forced spawn on a `locationId` the
   game or another file has is dropped by WTT (an error); an unknown map name loses the spawns without a word.
4. `spawns list` (`--references` adds the reference files' spawns), `spawns change <Id or map:index> --at ... --write`
   (anything not given is kept), `spawns remove <Id or map:index> --write`.

## The base game's loot

`loot` reads the base game's loot as the Zones tab's Loot page does: from an SPT install (the project's `database` or
`game`, the app's database setting, or the game the maps came from) and the imported maps (for the containers' places).
The chances are the real ones in a raid, worked out as the server draws (not the files' numbers), with the map's loot
multipliers: SPT's own, or those in the app's Settings > Loot (`multipliers.from_settings` says which).

- `loot map --map Customs`: how many spots and containers, loose loot spots used a raid, the multipliers.
- `loot item "Bolts"` (`--map`, `--kind loose,container,quest_item`): every map where it spawns, its average a raid
  (`per_raid`, counting SPT's limit), and its likeliest spots with their chance in a raid.
- `loot spot --map Customs --at x,z` (or `--id <locationId or container id>`): what the spots there can hold, each
  item's chance when the spot has loot (`when_there`) and in a raid.

Seasonal-event items are left out, as outside the events. Use it to place an item spawn beside the game's own
(`spawns make`), or to tell how rare an item a quest asks for is.

## Trader offers

`offers` works on the project's `assort` file, the same offers a quest's `AssortmentUnlock` reward makes or unlocks:

- `offers list` (`--item <part of a name>`): each offer's item, price (`price`: the barter options, money or items),
  `loyaltyLevel`, `stack`, `buyLimit` and the quest locks on it.
- `offers add --item "Bolts" --price 12000` (`--currency dollars`, or `--barter "Screw nuts=2"` repeated; `--composite
  <name>` for a composite item; `--level`, `--stack`, `--buy-limit`, `--id`), then `--write`.
- `offers change <offer id, or the item only one offer sells> --price ... --level ... --write`: what isn't given is
  kept. `offers remove <offer> --write` also removes its quest locks and names the quests whose unlock rewards are
  left pointing at its item.

How they reach the game: a mod's own trader loads its assort with the trader (the file beside its `base.json`, which
the project edits in place), so `package` leaves it alone. For a base-game trader (Prapor, ...), `package` writes the
offers the trader doesn't sell already to `db/CustomAssortSchemes/<assort file name>.json` as `{trader id: assort}`,
which WTT-CommonLib merges into the trader when the mod calls `CustomAssortSchemeService.CreateCustomAssortSchemes`.
Offers whose id the base game's assort has (when the game data read is an SPT install's) are left out.

## Composite items

A composite item is an item with its parts (a weapon with its mods). The app keeps the ones you save in
`data/my_items.json` (its Composite items tab, shared by every project); the base game's are its presets. A spec's
`"composite"` (item rewards, assort unlocks) and `offers add --composite` take either by name.

- `composites list` (part of a name), `composites show <id or name>` (its parts, with names).
- `composites make --name "My M4" --from "<a preset or saved one>"` copies one; `--parts parts.json` reads raw parts
  (`[{_id, _tpl, parentId, slotId, upd}]`); `--item <main item> --mod mod_magazine=<item>` (repeatable) puts parts in
  the main item's slots. Ids are always new. Read its `problems` (the app's checks), then `--write`.
- `composites remove <id or name> --write`. Base-game presets can't be changed, only copied.

Slot names (`mod_magazine`, `mod_stock`, ...) are the item template's `_props.Slots[].name`; copying a preset and
changing it with `--parts` is the easy way to a working weapon.
