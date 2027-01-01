# Developer notes: the command line, the map import and quest zones

***This was created quickly with AI and has not been rewritten for clarity yet, so pardon the dense language.***

How the code behind `python -m cli` works, what it relies on in the game, and how to keep it right. For using it, see
[README.md](README.md); for the rest of the program, [../DEVELOPING.md](../DEVELOPING.md). Everything here is Qt-free except `cli/render.py` and the 3D zone editor (`ui/view3d/`,
`ui/zones_tab.py`), which the app shows as its Zones tab and `zones edit` opens as a window of its own.

## Layout

Two folders hold this part of the program, apart from the app's window:

```
src/
  cli/          the command line, its docs, and server_check (.NET)
  maps/         the game's maps and quest zones: map import, zones and their checks, item spawns, places, buildings
  core/, schema/   shared with the app: quest schema and checks, game data, references, documents, settings
  ui/, main.py     the app's window, including the Zones tab's 3D editor (ui/view3d, ui/zones_tab.py)
  data/maps/    the imported maps (made by `maps import`, git-ignored)
```

Imports only go one way: `cli` uses `maps`, `core` and `schema`; `maps` uses `core` and `schema`; neither imports `ui`,
except `zones edit`, which opens the app's Zones tab (`ui/zones_tab.py`) as a window.
The app uses `maps.zones` for its zone checks (`schema/validate`, `core/references`, `ui/main_window`). The command
line deliberately builds and checks quests with the app's own `schema` (`registry`, `validate`, `locale`, `assort`),
so both report the same problems: those modules are shared, not part of either side.

| Module | What it does |
| --- | --- |
| `cli/main.py` | The commands (argparse). Each `cmd_*` prints JSON and returns an exit code. |
| `cli/workspace.py` | `Workspace`: the project file's documents (`core.documents.Document`, the item spawn file among them), game data (`database`, else the game folder's, else the app's setting, else the bundled copy), language, references (the project's list, else the app's), the app's saved composite items, the zone index, and the base game's loot of a map (`loot`, as the Zones tab finds it: `loot_databases`, Settings > Loot's multipliers). `sources()` says which were used. |
| `cli/project.py` | `project init`: project files per trader of a WTT-CommonLib mod; finds trader `base.json` files and the assort beside them. |
| `cli/spec.py` | Quest specs: `build_quest` (spec to quest JSON), `describe_quest` (quest JSON to spec), `Resolver` (names to ids), `apply_quest` (into the workspace). |
| `cli/render.py` | Top-down PNGs of a map (Qt, off screen). |
| `cli/usage.py` | `usage`: the values the base game's quests give a field, with worked-out fields (`PSEUDO`: a counter's `steps`, a reward's `money`). |
| `cli/servercheck.py` | `check --server`: finds `SPT_Runtime`, runs `cli/server_check --json`, turns its report into problems. |
| `cli/package.py` | `package`: the project's files in WTT-CommonLib's folder layout. |
| `cli/main.py` (`cmd_composites_*`) | `composites`: the app's saved composite items (`core.library.Library`, `data/my_items.json`), changed in memory and saved only with `--write` (`Library.add` and `remove` would save at once). |
| `cli/offers.py` | `offers`: the assort's offers described, found by id or item, changed; which of them `package` writes (`package`). New offers are built by `cli/spec.build_offer`, as an AssortmentUnlock's are. |
| `cli/loot.py` | `loot`: a map's loot (`Workspace.loot`) as the Loot page gives it: a summary, an item's spots by chance, what a spot holds, the area a spot is in. |
| `cli/questdata.py` | WTT-CommonLib's `QuestSideData.json` and `QuestTimeData.json` (a spec's `onlyFor` and `dates`: `parse`, `describe`, `apply`, `forget`, the checks in `problems`) and quest images (`image_problems`, `package`). |
| `cli/spawns.py` | The project's item spawn file for `spawns` and `check`: reading it and the references' spawn files, the checks as the Zones tab runs them (`check`, `problems`), finding a spawn by Id or `map:index`, putting a new one on the floor (`place`). |
| `maps/unity.py` | A read-only reader of the game's Unity files: serialized files, the objects the import needs, navmesh tiles. |
| `maps/mapdata.py` | `import_maps` (game files to `data/maps`), `MapData` (reading it back), `ObjectIndex` (a map's named objects), `map_scenes` (which scenes make up each map), `find_objects` (live), `game_version` and `older_maps` (which maps aren't from the game as it is now). |
| `maps/navmesh.py` | `NavMesh`: floor heights at a point, polygons near an area, sampling a box. |
| `maps/geometry.py` | Vectors, quaternions, `Box` (an oriented box: contains, overlaps, footprint). |
| `maps/zones.py` | `Zone`, `ZoneIndex`, the WTT zone file format, which zone kinds each condition takes (`ZONE_FIELDS`), the quest and zone checks, `make_zone`. |
| `maps/spawns.py` | `Spawn`, WTT-CommonLib's item spawn files (CustomLootspawns: reading, `spawn_record`, `changed_record`, `add_spawn`), the map names WTT finds (`server_map_names`), the spawn checks (`check_spawn`, with `ItemFacts`). |
| `maps/loot.py` | The base game's loot on a map, from an SPT install's files: `load` (and the copy kept beside the maps), `Loot` (the spots, what each can have, the chances in a raid, where an item spawns). |
| `maps/places.py` | `zones find`: places by the names players use, from `maps/places.json`, the areas and the object index. |
| `maps/buildings.py` | `zones building`, `make --building`, `check --rooms`: a building's outline, storeys and rooms. |
| `maps/places.json` | Hand-written: other words for search words (`synonyms`) and named places with their anchors (`places`). |
| `maps/walls.py` | The walls players bump into: which colliders (`WALL_LAYERS`), reading their meshes (`Meshes`), the walls file per map (`write`, `load`). |
| `maps/triangles.py` | `Triangles` (numpy): a map's floor cut into triangles, and the first one a ray hits (`pick`, with a height cut); the floors at many spots at once; the walls' outline at a cut (`section`); rays and boxes. |
| `ui/view3d/camera.py` | The 3D view's camera: matrices, the ray under a pixel, orbit, pan, zoom, frame. No Qt. |
| `ui/view3d/handles.py` | The selected zone's handles and what dragging one does to its box (`Drag`). No Qt. |
| `ui/view3d/view.py` | `MapView`: the OpenGL view (floor, walls, zones, outlines) with a QPainter overlay (labels, handles, floor samples) and the mouse. |
| `ui/view3d/loading_panel.py` | `LoadingPanel`: "Loading <map>", a bar and the step, over the view while a map is read (`MapData.prepare`). |
| `ui/view3d/cut_slider.py` | `CutSlider`: the height slider beside the view (hide everything above a height), stopping above the storeys at the middle of the view (`Floors.storeys_at`). |
| `ui/zones_tab.py` | `ZonesTab` (the app's Zones tab: your zone file and your item spawn file, each a `Document`; the game's and the references' zones and the references' spawns; checks as you go) and `ZonesWindow` (`zones edit`). |
| `ui/loot_page.py` | `LootPage`: the Zones tab's Loot page (the spots on the view, the item search, a spot's items, copying one to your spawn file). Its widgets are in `zones_tab.ui`. |
| `cli/server_check/` | A .NET program that loads quest files with the SPT server's own code (see below). |

References are `core/references.References`: the app's list (`data/references.json`), or `References.of(paths)` for a project's list (kept in no file, never saved). Besides quests, locale, assorts, item templates, trader files and zone files, it reads WTT-CommonLib `CustomItems` files (`CUSTOM_ITEMS`: entries with `itemTplToClone`, named from their `locales`; `custom_items()` for the spawn checks) and item spawn files (`SPAWNS`, `spawn_files()`). A reference file that is also open for editing is left out of every lookup while it is open (`set_open(owner, paths)`: the main window's four files, the Zones tab's zone and item spawn files, a project's own files in `Workspace`), so a stale copy on disk neither keeps a deleted id known nor lists a zone twice.

The app uses the same pieces: `schema/validate.validate_quests(..., zones=)` adds the zone checks, `MainWindow.zone_index()` builds the index (imported maps plus zone files among the references, rebuilt when the references change), and quest zone files are a reference kind (`core/references.ZONES`).

## Command conventions

- Output is JSON on stdout. Failure is `{"error": ...}` with exit code 1 (`CommandError`); a spec with problems also has `"problems"`. `--strict` turns errors found by a check into exit code 1.
- Changing commands are dry runs until `--write`. They change the workspace's `Document`s in memory, report, and save only with `--write` (`Workspace.save` writes the dirty documents).
- A new command is a `cmd_*` function plus its parser entry in `parser()`. Test it through `main([...])` (see `run()` in `tests/test_cli.py`).

## Quest specs (`cli/spec.py`)

**Building.** `build_quest` starts from `schema.quest.make_quest` and `schema.registry.new_item` for every condition and reward, so new items look exactly like the app's. Each spec key is a schema field, converted by `convert()` by the field's kind (`schema/fields.py`). Keys the kind's base has but no field shows (`index`, `parentId`, ...) are set as given; anything else is a problem. Problems are collected (`_Problems`) and raised together as `SpecError`, each with a path like `finish[1].conditions[0].target`.

**Names.** `Resolver` looks names up in the same rows as ID Lookup (`core.lookup.build_rows`, so reference files count). A name must match exactly (any case, items also by short name). An id is kept as is. Several matches or none is an error listing candidates. Special cases:

- A quest's `location` is a map's `_id` (`game.json`'s `maps`); a `Location` condition's `target` is a map key (`bigmap`). The game compares the raid's map key with `Location` targets exactly (`EFT.Quests.ConditionLocationProgressChecker`), so a map `_id` there never matches. The app's Location field and `schema/validate._check_map_keys` follow this too.
- `Quest` targets can name another quest of the same spec file (`Resolver(batch=...)`).
- Item rewards: parts are built from `items` / `composite` / `parts`; `value` is always `schema.rewards.item_count(parts)`.
- Assort unlocks: `offer` (an existing offer) or `item` / `composite` with a price (a new offer via `build_offer`, which `schema.assort.new_offer_from_parts` builds and `offers add` uses too). Either way the quest lock goes in `locks` and `apply_quest` writes it to the questassort.

**Shorthands, ref and after.** `expand()` runs on the condition lists before anything is built: it gives every `ref` an id (the condition's own `id` if it has one), writes out the shorthands (`SHORTHANDS`: `Visit`, `Kill`, `SurviveAndExtract`, each a CounterCreator spec) and turns `after` into `visibilityConditions` (CompleteCondition entries with new ids). The rest of the build sees only ordinary specs, so a shorthand's problems are reported at the written-out keys. `describe_quest` never writes shorthands. Their defaults follow `usage`: survive-and-extract counters are Completion with ExitStatus Survived and Transit (37 of 109 base-game ExitStatus steps; 65 of the 82 ExitStatus + Location counters are Completion).

**Money rewards.** A new Item reward whose items are all money gets `findInRaid: false` (431 of the base game's 456 money rewards), set before the spec's own keys. `describe_reward` mirrors it: for a money-only reward it writes `findInRaid` only when it is true, so the round trip still holds. A count over the item's stack limit is left alone: the server splits it (`RewardHelper.ProcessReward` "fixes stack sizes"; 63 base-game rewards rely on it).

**Describing.** `describe_quest` writes only what differs from a new item. Values of the wrong type for their field (the base game has a few, like a count written as `"1"`) go under `extra` (`_fits`); keys a new item has that the quest lacks go under `omit`; plain item rewards become `items` entries with their part ids.

`quest show` also describes base-game and reference quests (`cli/main._other_quest`), with their own text, so an agent can copy how the base game builds something; those are only read, never written.

**The invariant.** `build_quest(describe_quest(q)) == q` for every base-game quest, enforced by `test_every_vanilla_quest_is_described_and_built_again_unchanged`. That is what makes `quest show` then `quest update` safe: only the edit changes. A change to either side must keep that test passing.

## The map import (`maps/unity.py`, `maps/mapdata.py`)

The maps are the game's built-in scenes. Scene N of the build is the file `EscapeFromTarkov_Data/levelN`; its assets (meshes, the navmesh) are in `sharedassetsN.assets`. The scene list is the first field of `BuildSettings` (class 141) in `globalgamemanagers`.

**File format.** Unity serialized files *without type trees*, format 22 (SPT 4.1, Unity 2022.3) or 23 (SPT 5.0, Unity 6000.5), so every object layout is written out by hand in `maps/unity.py`. Header: big-endian `u32 metadataSize, fileSize, version, dataOffset`, an endianness byte, 3 reserved bytes, then (format 22) `u32 metadataSize, i64 fileSize, i64 dataOffset, i64 unused`. Format 23 has zeros where the old sizes were, then `i64 metadataSize, i64 fileSize, i64 dataOffset`, the endianness byte and 7 reserved. The metadata and every object the import reads are laid out the same in both. Metadata (little-endian): Unity version string, platform, type-tree flag (must be 0), types (`classId, stripped, scriptIndex`, a 16-byte script hash for MonoBehaviours, a 16-byte type hash), objects (aligned `pathId i64, start i64, size u32, typeIndex i32`), scripts (`fileIndex, pathId`), externals (file names; file index n means `externals[n-1]`). Strings are length-prefixed and padded to 4 bytes; references are `(fileIndex i32, pathId i64)`.

**Objects read**, with their class ids: GameObject 1, Transform 4 (and RectTransform 224), Mesh 43, MeshCollider 64, BoxCollider 65, TagManager 78 (the layer names), MonoBehaviour 114 (only its common start; the reader is left at the script's own fields), MonoScript 115 (for the class name), BuildSettings 141, NavMeshData 238. One quirk found by dumping raw bytes: a 2022.3 Collider has `IsTrigger, ProvidesContacts` in one aligned block and `Enabled` in the next, so a BoxCollider's size and centre start 8 bytes after the layer fields; a MeshCollider then has `Convex` (aligned), `CookingOptions` and the mesh reference. `TransformCache.world` composes parent transforms (rotation, scaled position, lossy scale).

**Zones.** A zone is a MonoBehaviour whose script class is in `TRIGGER_CLASSES` (`EFT.Interactive.ExperienceTrigger`, `PlaceItemTrigger`, `QuestTrigger`, `TriggerWithId`; the id is their first field `_id`) or `FlareShootDetectorZone` (`zoneID`, then the flare type and its trigger handlers, whose objects can hold the colliders). The zone's box is every BoxCollider on its object: center = position + rotation × (center × lossy scale), size = size × lossy scale. One zone id can have several boxes and kinds.

**Which scenes make up a map.** `map_scenes()` (from the SPT version's `game.json`) maps each location id to its scene folder, minus some scenes. The game's own description is in `StreamingAssets/Windows/maps/*_preset.bundle`, but presets nest other presets by GUID, so the folder rule is used and was checked instead: every zone the base game's quests use is found on the quest's own map. Factory day and night are `Factory_Rework` with different quest scenes (the old `Factory` folder is unused); Sandbox and Sandbox_high differ by their `_AI` scene. In 5.0 the dark Lab is the Lab's scenes with an `_AI`, `DesignMain` and `Sound` scene of its own; that `_AI` scene has no navigation mesh, so it takes the Lab's (`floor` in `game.json`).

**The game's version** (`game_version`) is `EscapeFromTarkov.exe`'s file version, e.g. `0.16.9.40743` (the build is the last part; SPT 4.0 is `40087`, 5.0.0 `1.3.5.48982`). `import_maps` refuses the game of another SPT version than the current one (`WrongVersion`), kept in each map's json as `game_version`. It is read from the program's bytes: the exe has two `VS_VERSION_INFO` blocks, the game's and Unity's (`2022.3.43.18813`), and the game's is the one naming Tarkov. Every file is swapped in when written (`jsonio.replacing`), so the Zones tab can read a map while the maps are imported again. The tab compares the maps with `ZonesTab.game_dir` (`zones edit` gives the project's `game`), else the game the SPT database in the settings is in (`game_holding`), else the one they were last imported from, and shows a notice when `older_maps` finds any; maps imported before the version was kept can't be told.

**Floor.** The bots' navigation mesh: the largest NavMeshData in the sharedassets of the map's `_AI` scene (Woods has two). Each tile starts `VAND` (`DNAV` little-endian) version 16 with a 72-byte header: at offset 20, `polyCount, vertCount, detailMeshCount, detailVertCount, detailTriCount, bvNodeCount`, then the bounds and a quantisation factor. Then `vertCount` float triples (world coordinates: the game's zones sit on it), then `polyCount` 32-byte polygons (`u16 verts[6], u16 neighbours[6], u32 flags, u8 vertCount, u8 area, 2 bytes`). Only vertices and polygons are read; a height comes from the triangle of the polygon's fan under the point (see Floors).

**Walls** (`maps/walls.py`). The colliders that stop a player: enabled, solid (not trigger) MeshColliders, BoxColliders and TerrainColliders on an active object whose layer is in `WALL_LAYERS` (`LowPolyCollider`, `DoorLowPolyCollider`, `Terrain`: the client's `LayersMaskController.PlayerCollisionTestMask` less `Player`; `HighPolyCollider` is for bullets). The layer numbers come from `TagManager` in `globalgamemanagers`. A MeshCollider's mesh is usually in another scene's shared assets (`sharedassets5.assets` holds many), and the mesh's corners are in the `.resS` file beside it (`m_StreamData`: offset, size, file name); `Meshes` opens each file once and reads each mesh once. The Mesh layout (`read_mesh`) skips blend shapes, bones and the compressed mesh (the game's collision meshes aren't compressed: all 1 900 of Customs' read); in 2022.3 an `int m_CookingOptions` follows `m_MeshUsageFlags`. Corners are the first channel (float or half); each stream follows the last on 16 bytes; indexes are 16- or 32-bit, plus each part's base vertex. Stored as each distinct mesh once plus a 3 x 4 matrix per copy (`<location>.walls.npz`: Customs is 1 900 meshes and 47 000 copies (box colliders included), 2.8 million triangles placed with its two terrains; Lighthouse is the most, 8.2 million). `load` places them and turns a mirrored copy's triangles back round, so that a floor's normal (`cross(b - a, c - a)`) points up for every triangle.

**Terrain.** Every outdoor map but Ground Zero has Unity terrains (Interchange four, Lighthouse six: 700 m squares of 1025 x 1025 heights, 0.68 m apart); the ground outside where bots walk, such as all round Interchange's mall, is only there. A TerrainCollider (class 154) is the common collider start then `m_TerrainData` (a TerrainData, class 156, in the terrain scene's sharedassets). The TerrainData's splat and detail databases aren't read; `read_heightmap` finds `m_Heights` by its size ((2^k + 1)^2 int16) and checks what follows: `m_Holes` ((n - 1)^2 bytes, 0 for a hole: Customs, Shoreline, Reserve and Lighthouse have some), `m_HolesLOD`, a bool, `m_PrecomputedError` and `m_MinMaxPatchHeights` (floats), `m_Resolution` (n again), `m_Levels`, `m_Scale` (metres per height along x and z, and the height of 32766). Heights go a row per z; a height h is `position.y + h / 32766 * scale.y` (checked against the navmesh: within 0.13 m where both are ground). A terrain's position is its transform's; it is never turned or scaled. The AI scenes have copies of the terrains on the Grass layer, so the layer rule leaves them out. Full detail would be 2 million triangles a terrain, and even a 1.4 m grid is 0.8 m off at cliffs, so `terrain_shape` cuts it into squares of up to 64 heights, split in four until within `TERRAIN_TOLERANCE` (0.1 m) of every height inside: 200 000 to 310 000 triangles a terrain.

**Floors.** `MapData.floors` (`Floors`) is the navmesh plus the walls' tops: triangles facing up and level enough to stand on (`Triangles.floors_at`, normal at least 0.7 up). A wall top within 0.4 m of a navmesh floor is that floor; tops more than 15 m below the navmesh's lowest point are left out (Customs and Reserve have a plane at -99.5 m under everything). The zone checks, `make_zone`, `walkable_span` and `zones at` use it: it knows the storeys bots never walk and every step of a stair. The checks look at a zone's footprint every 0.5 m, but at most `MOST_SAMPLES` (2 500) spots, further apart under a big zone, and look them all up in one call (`floors_under`, then `floors_at_points`, which works square by square): one at a time, a 100 m zone such as `kill_in_forest_customs` was 40 000 lookups and 3.7 s per click or drag step in the Zones tab; now it is 40 ms. The navmesh's own height inside a polygon comes from the fan triangle holding the point: polygons aren't flat, and a plane through their first three corners was metres off at some (Factory at 0, 0 gave -12.5 m for a floor at 0.05 m).

**Areas.** `scene_area`: a scene whose name doesn't say it holds lighting, sound, bots and so on is a place (`custom_Obshezhitie` is the Customs dorms). Its extent is the 2nd to 98th percentile of its objects' positions.

**Objects.** `scene_objects`: every GameObject with a name, at its Transform's world position, leaving out the copies models have for levels of detail, shadows, ballistics and colliders (`_COPY_NAMES`). Across a map's scenes, one object per (name, position to 0.1 m). Reserve has about 394,000 objects and keeps 200,000 (1.6 MB compressed). Scenes are read once for zones, area and objects together; a scene's objects are let go once no later map uses the scene (Factory and Sandbox share scenes).

**Output.** `data/maps/<location>.json` (zones, areas; small, read by the app's checks), `<location>.navmesh.json.gz` (read only when a floor is needed), `<location>.walls.npz` (read when the 3D view or a floor check needs it; a map imported without it just has no walls), `<location>.containers.json` (`{format, containers: {id: [x, y, z]}}`, read for the loot; a map imported without it shows no containers) and `<location>.objects.json.gz` (`{format, scenes, names, objects: flat [name index, scene index, x, y, z in cm, ...]}`, read only when objects are searched). `FORMAT` is stored in each; bump it when the records change, and `MapData.load` refuses old files with "import the maps again". A map imported before objects were indexed has no objects file: `MapData.objects` is None and the commands say to import again. The import takes about two minutes for every map. The data comes from the game, so `data/maps/` is git-ignored and never shipped.

**Containers** (`scene_containers`). SPT's loot files name every container and give no position for any (all are 0, 0, 0): the game finds them by id in its scenes. A container is a `LootableContainer` MonoBehaviour; its fields aren't all known (its base class has dozens), so its id is found by its place among the object's texts: the first that isn't an item id (a locked one's key id comes before it), with an item id, its Template, after it. Keep to the object's own size (`sf.objects`): a `Reader` runs on into the next object. This places 7 091 of SPT 4.1.6's 7 092 containers (one on Woods isn't in the scenes).

## Places and buildings (`maps/places.py`, `maps/buildings.py`)

**Places.** The game's files rarely use players' names: the White Knight on Reserve is the objects `Reserv_Base_PTOR2_*`, its sound rooms `rem_block_01_*` and a marker `white_horse` (in `Reserve_Base_Scripts`, beside `white_bishop`, `black_pawn`, ...); Reserve's chess signs are `reserve_sign_chess_horse` (knight), `_elephant` (bishop), `_ferz` (queen), `_rook`, `_pawn`. `find` tries each search word as itself and as its `synonyms`, then ranks: named places (`maps/places.json`), areas, then groups of matching objects within 20 m (whole-word matches and short names first; objects at the origin are scene folders and are skipped). A named place's `at` is checked by hand; its `objects` anchor shows it is still in the game (`anchors`, or a warning). Add a place only once it is checked, and say how in its note.

**Buildings.** `building_at` was written before the import read walls (a probe of the White Knight's scene had found its BoxColliders are doors and props, the walls being mesh colliders), and it still doesn't use them: it works from the navmesh and the objects:

1. The ground is the middle of the lowest floors on rings 24 to 40 m around the spot.
2. The building is the connected patch of floor more than `UP` (2 m) above the ground nearest the spot, sampled every `STEP` (0.75 m): upper storeys and roofs. A building with no upper floor bots walk has no outline (its rooms are still listed).
3. The outline is the smallest rectangle around the patch over every angle in 0.5 degree steps, ignoring the outermost 0.2% of samples each side (1% cut the corners and turned a test building 1.5 degrees).
4. Storeys are peaks of the floor heights inside it (quarter-metre bins, at least `MIN_STOREY` 10 m², 1.8 m apart). Stairs and ramps join storeys, so splitting by gaps doesn't work. A storey more than 2 m below the ground is marked `below_ground` and left out of the zone (under the White Knight runs a tunnel at -15.5 m).
5. Rooms are objects inside the outline whose name has a room word (`ROOM_WORDS`, whole words: Broom isn't a room) or says a storey (`floor_number`: Floor_2, f2, 2nd floor, 2F), not in a lighting scene (its light groups are called Floor1, Floor2, ...). A storey only the names give (a 2F bots never walk) is added at the median height of its rooms less 0.3 m.
6. The zone spans the outline plus a margin, from the lowest storey less `SINK` to the top storey plus `REACH_ABOVE` (2.5 m).

On the White Knight this gives 23.4 x 11.8 x 34.4 m at 15.5 degrees, matching a zone placed by hand.

## Zone rules and where they come from

From the client (`Assembly-CSharp`, readable in the 4.1.6 decompile):

- `TriggerWithId.TriggerEnter` adds the zone id to `Player.TriggerZones`, which the InZone checks read (kills, damage, exit, item use, health effects: `BaseStatisticsManager`, `Player`). `ExperienceTrigger` calls it and also fires `SpecialPlaceVisited` (VisitPlace).
- `PlaceItemTrigger.TriggerEnter` doesn't call the base: it sets `Player.PlaceItemZone` and never joins `TriggerZones`, so a placeitem zone can't satisfy InZone. Leaving any placeitem zone sets `PlaceItemZone` to null, hence the overlap warning.
- `FlareShootDetectorZone` isn't a `TriggerWithId`: the game's own flare zones never count as inside.

From WTT-CommonLib (`WTTClientCommonLib.Services.QuestZones`): a zone is a new object with a trigger BoxCollider of size 1, positioned at `Position`, turned by `Rotation`, scaled by `Scale` (so Scale is the box size), numbers parsed from strings; `ZoneLocation` is compared with the raid's map id ignoring case. `visit` is an ExperienceTrigger, `placeitem` a PlaceItemTrigger, `botkillzone` a TriggerWithId, `flarezone` a `ZoneFlareTrigger` (a TriggerWithId that calls the base, so it counts as inside) with a `FlareShootDetectorZone`, `salvage` a `SalvageItemTrigger`.

`ZONE_FIELDS` in `maps/zones.py` encodes these per condition (ask `accepts`: where to plant or mark is `zoneId` in 4.1 and the list `zoneIds` in 5.0, the only one each client's `ConditionZone` has). A zone of the wrong kind is an error (the condition can't be done); an unknown id is a warning only when maps are imported (it may come from a file the program isn't told about).

**Floor checks are warnings only.** A trigger fires when the player's body touches the box, so a box is reachable when a floor lies between its bottom minus a player's height and its top. The navmesh leaves out rooms bots never enter, upper floors and crate tops: 20 boxes of the game's own zones are metres from any floor it has. `floor_report` therefore never returns errors.

**Slopes.** A new zone's bottom sits `SINK` below the floor at its middle, which on stairs is halfway down the flight. `walkable_span` follows the floor from there across the zone's footprint, sample to sample (0.5 m), up or down less than `STEP_DOWN` (1.6 m): the floor map draws stairs in coarse steps (the old gas station's on Customs has a 1.47 m step), but storeys are further apart. `make_zone(slope=True)` (`zones make --slope`) puts the bottom at the lowest floor of that walk; without it a note says when the walk goes below the zone. It is opt-in: a room zone beside a stairwell would otherwise reach down to the storey below.

## Item spawns and where their rules come from

A mod adds items to a map with WTT-CommonLib's loot spawn files: every `.json` in its `db/CustomLootspawns/CustomSpawnpointsForced` and `CustomSpawnpoints` folders, each `{map name: [spawn point]}`, the points shaped like the base game's `locations/<map>/looseLoot.json` ones. `maps/spawns.py` reads and writes them; the Zones tab's Item spawns page edits one such file. From WTT-ServerCommonLib 2.0.15 (`WTTCustomLootspawnService`) and SPT 4.1.6 (`LocationLootGenerator`, `LocationTable`; 4.0.13 is the same where it matters):

- **Which folder.** A forced file's points are added to the map's `spawnpointsForced` (where the game's quest items are), unless one with the same `locationId` is there already (the game's, or a file read before). A loose loot file's are added to `spawnpoints`, or merged into the point with the same `locationId` (its items added, its probability taken). The folder decides, so `file_forced` reads it from the path (a file outside both folders isn't read by WTT; the tab says so).
- **Which spawn.** Every raid: the forced points, plus the loose ones with `IsAlwaysSpawn`. Those that share a template `Id` are alternatives: `ChooseForcedPositions` draws one of them by `probability`. The other loose points are drawn from with the map's own (probability 1 always, else weighted by it). So a new spawn gets an `Id` of its own (`<item name> [uuid]`, as the game's are `<object> [guid]`) and a `locationId` of its own (its position, `(x, y, z)`); `changed_record` keeps the `locationId` following the position only while it was the position (rtt2's are written `(x y z)` and are left alone).
- **Which item.** A spawn every raid spawns the first entry of `Items` with its children (new ids; `Root` is set by the server, so a stale one is harmless). Loose loot draws an entry whose `composedKey` is in `itemDistribution`, so `spawn_record` writes both, keyed by the item's id. Money and ammo get a random stack (`StackMinRandom`..`StackMaxRandom`); ammo boxes and magazines are filled by the server.
- **The map's name** goes through `LocationTable.GetMappedKey`, whose list (`server_map_names`, by SPT version) has each map's id in small letters and the server's own name (`bigmap`, `Bigmap`); anything else is kept as given and then never matches a map, so its spawns are dropped without a word. The tool's own key for Ground Zero (high) is `Sandbox_high`, which isn't in that list: new spawns go under `file_name_of` (the id in small letters), and `check_spawn` flags any other name.
- **Position and Rotation** are `x, y, z` in small letters (4.1's `Vector3`, 4.0's `XYZ`; the server's JSON options are case sensitive), Rotation as Unity's Euler angles in degrees. rtt2's files write Position as `X, Y, Z`: the server keeps those as unknown keys and passes them on, so whether the item lands there is up to the client's JSON reading. `check_spawn` warns, and any change made in the tab writes them in small letters.

The command line runs the same checks (`cli/spawns.py`): `check` and `spawns check` give every spawn the floor of its map (when imported), `ItemFacts` from the game data and the references' WTT custom items, the other spawns (the file's and the references' spawn files) and the map's loot (`Workspace.loot`), as `ZonesTab._check_spawn` does. `project init` makes a mod's first spawn file (the forced folder's first) the project's `spawns` and the rest references; `package` writes it into the `CustomLootspawns` folder its own path names (forced when it doesn't say, as the tab has it).

The spawn checks are errors only where the server or WTT would surely drop the spawn (an unknown map name, no item, no item for loose loot to draw, a probability of 0, a forced `locationId` taken), else warnings. The floor check uses `MapData.floors`, so with the walls read it knows tables and shelves: an item falls onto what is under it when `useGravity` is on (the tab's default: new spawns go `LIFT` above the spot clicked), and stays put when it is off.

## The base game's loot (`maps/loot.py`, `ui/loot_page.py`, `cli/loot.py`)

Read from an SPT install (`ZonesTab.loot_databases`: the settings' database, the game data's, the one in the game the maps are compared with, the one they came from); the bundled data has no loot. The sources, per map: `looseLoot.json`, `staticContainers.json`, `staticLoot.json`, `statics.json`, and `configs/location.json`, `item.json` and `seasonalevents.json`. Lighthouse's loose loot alone is 126 MB and takes 850 MB of memory to read, so `read_files` turns them into numpy arrays that `load` keeps as `<location>.loot.npz` beside the map (under 1.5 MB each), stamped with the files' sizes and times: 0.1 to 2.6 s the first time, 0.03 s after. Bump `loot.FORMAT` when the arrays change. A map's two multipliers are applied when `Loot` is made, not when the files are read (container counts are kept as the files have them, `static_multiplier` apart), so the overrides in Settings > Loot (`loose_loot_multipliers`, `container_loot_multipliers`: `map=number, ...`) change the chances without reading the files again. The command line (`Workspace.loot`, used by `loot` and the spawn checks) looks for the install as the tab does (`Workspace.loot_databases`: the project's database, its game's, the app's setting, the games the maps came from) and takes the same settings.

**The number in the files isn't the chance.** Each of these was checked against a simulation of the server's code (`LocationLootGenerator`, SPT 4.1.6) on nine maps, and in `tests/test_loot.py`:

- Loose loot: N = round(`looseLootMultiplier` x Normal(mean, std)) spots are drawn by probability without putting back (`DrawAndRemove`), after those with probability 1. That is the same as giving each spot an exponential number over its weight and taking the N smallest, so with many spots a spot's chance is close to 1 - exp(-k w), k making the chances add up to N (`_solve`), averaged over 15 sizes of N. Off by 0.4 points on average and 5 at worst; the listed number is off by up to 50.
- `IsAlwaysSpawn` spots and the forced ones (all quest items) come every raid, but those that share a template id are alternatives (`ChooseForcedPositions` pools both kinds).
- Containers are drawn from their group by `Draw`, which does put back, so one can be drawn twice and others are left out: 1 - (1 - w / W)^n. Those in no group are first let through by their probability, then as many are drawn (again putting back) from those. The listed number is off by up to 90 points.
- A container's items are drawn without putting back, by the container type's list and count. Items that don't fit are dropped by the server; that isn't counted.
- Left out, as the server leaves them out outside the events: spots whose template id starts with "christmas" (249 of Customs' 1 768), `christmasContainerIds`, the version's `seasonal_items` (hard-coded in `SeasonalEventService`, so check them after an SPT update) and `lootableItemBlacklist`. `lootMaxSpawnLimits` caps an item's expected number.

**What SPT 5.0 draws differently** (`maps.loot.rules`, from `game.json`): a container drawn from its group isn't put back, and one in no group just has its own chance; a spot that is always there needs luck too, the probabilities of its places added up, and has one of its items by chance; the quest items and what is always there count toward N; the Scourge event's spots are left out. The loot is only taken from an install of the current version.

**For your spawns** (`spawns.check_spawn(loot=)`): a `locationId` the game's own spawn has (forced: WTT skips yours; loose: it merges yours into that spot), and the real chance of a loose one by chance (`Loot.chance_of`, with the other spawns of your file and the references in the draw).

## After a game update

For a new SPT version (5.1, say), first give it a key in `core/versions.py` and a folder `data/games/<version>/` with a
`game.json` copied from the last one ("SPT versions" in `../DEVELOPING.md`). For an update of one it knows, start at 1.

1. Refresh the version's data, from `src`. The first two tell the version from the folder:

       python tools/bundle_database.py "<SPT_Data/database folder>" --languages en
       python tools/profile_samples.py "<SPT_Data/database folder>"
       python tools/extract_server_models.py <version> <a checkout of server-csharp at that release> "<source, in words>"

   (A decompile works for the last too: `ilspycmd -p -o <a new folder> "<SPT_Runtime>/SPTarkov.Server.Core.dll" -r
   "<SPT_Runtime>"`.) It prints a note for every type it found no declaration of: there should be none.
2. Check `game.json` against the new files: `maps` (key and `id` from `locations/*/base.json`; `server` and `other_maps` from
   the server's `LocationTable._locationMappings`; `folder` and `skip` from the game's scene list), `seasonal_items`
   (`SeasonalEventService`), `loot` (`maps.loot.rules`, from `LocationLootGenerator`), `spt`; and `traders.json`.
3. Run the tests. Those that run for every version compare the schema with the base game's quests: a new kind, list or
   key shows up there. Then set `SPT_GAME` to the game's folder for `test_importing_a_real_map_finds_its_zones_and_floor`.
4. `python -m cli maps import "<game folder>"` (or **Reimport maps** in the Zones tab, which offers it when the game's version changed). A `FormatError` means the Unity version or a layout changed: dump the failing object's bytes (`SerializedFile.reader`) and re-check the layout, as was done for BoxCollider and Mesh. Each map's `wall_triangles` should be in the hundreds of thousands to millions; a map with far fewer has meshes the reader couldn't read (`Meshes.problems` says why).
5. `python -m cli maps verify "<that SPT's SPT_Data/database>"`. Expect only the ids the game itself lacks (in 4.1.6: `bunker2`, `Check_cinema`, `Labs_transits`, `1`; in 5.0.0 also `Witness_1_2_visit`, and `open_door`, `use_pump_station`, `Enable_Panel_Switch_01`, `Enable_Switch_Light_01` and `Error_Button_01`, which are switches and doors that complete the step themselves). Many missing ids on one map point at its `folder` or `skip` (a renamed or new scene folder).
6. `python -m cli check --server` on a project of that version: `cli/server_check` has to build against the new `SPT_Runtime` (its TargetFramework follows the server's .NET version).

## Checking files with the server's code

`cli/server_check` loads a quests file the way the SPT server does, using the server's DLLs from an install (it targets .NET 10, as SPT 4.1 and 5.0 do):

    cd src/cli/server_check
    dotnet run -c Release -p:SptRuntime="<SPT install>\SPT_Runtime" -- <quests.json> [<en.json>]

(or set the `SPT_RUNTIME` environment variable). It deserializes into `Dictionary<MongoId, Quest>` with the server's `JsonUtil` and converters; a bad id, enum value or missing required field fails there, as it would on server start. It then writes the quests back with the server's settings and compares, and lists keys no model has: the shipped server DLL gives every model an `ExtensionData` property (a Mono.Cecil patch at build time), which keeps unknown keys without any code reading them. The server's own 558 quests come out clean, which is the baseline.

With `--json` it prints one JSON object (`ok`, `quests`, `dropped`, `changed`, `added`, `unknown`, `locale_entries`, `error`). `python -m cli check --server` runs it that way (`cli/servercheck.py`): dropped keys and changed values are errors, unknown keys warnings. It finds `SPT_Runtime` from `--spt`, `SPT_RUNTIME`, the project's `spt`, then the project's `game` folder (SPT 4.1 and 5.0 install into the game folder).

## Packaging (`cli/package.py`)

WTT-ServerCommonLib's CustomQuestService reads `db/CustomQuests/<trader key>/{Quests,Locales,QuestAssort}` next to the mod's DLL (its log lines say "Loading quests for trader"; a trader key may be the id), and CustomQuestZoneService reads `db/CustomQuestZones`. rtt2-traders uses that layout with trader ids and an empty QuestAssort file per trader, and `package` writes the same: per trader the quests, the text of their keys, and the project's quest locks for those quests; and one zone file with every custom zone the quests use (from the project's zone files and reference files). It also writes the project's item spawn file in `db/CustomLootspawns/CustomSpawnpointsForced` or `CustomSpawnpoints` (WTTCustomLootspawnService.CreateCustomLootSpawns reads both). Then the quests' images (`db/CustomQuests/<trader>/Images`, copied from the project's `images` folders) and the project's `QuestSideData.json` and `QuestTimeData.json` (`db/CustomQuests`, written whole: they are shared by the mod's traders).

**Side, dates and images** (`cli/questdata.py`, from WTTCustomQuestService): `CreateCustomQuests` first reads `QuestTimeData.json` (`{quest id: {StartMonth, StartDay, EndMonth, EndDay}}`, SPT's JsonUtil) and `QuestSideData.json` (`CustomQuestSideConfig`: `usecOnlyQuests` and `bearOnlyQuests`, both `required`, so a file missing one isn't read; ids failing `IsValidMongoId` are skipped) from `db/CustomQuests`. A quest outside its window when the server starts isn't added; `IsWithin` makes `new DateTime(year, month, day)`, which throws on an impossible date (29 February too, in most years), so those are errors. The side lists go into the server's quest config (`UsecOnlyQuests`, `BearOnlyQuests`), which is what keeps a quest from a faction. Images (`.png .jpg .jpeg .bmp .gif`) in each trader's `Images` folder get the route `/files/quest/icon/<file name less extension>`. The spec keys `onlyFor` and `dates` aren't quest JSON: `build_quest` only checks them (`parse`), `cmd_quest_add` writes them after `apply_quest`, and `describe_quest` adds them from the project's files, so the round trip still holds (and `quest update` without them takes the quest out).

**Offers.** WTT-ServerCommonLib has no loader for a trader's whole assort: a mod's own trader brings its assort itself (rtt2's `*base.json` with the `*assort.json` beside it, loaded by the mod's trader code), and `WTTCustomAssortSchemeService.CreateCustomAssortSchemes` reads `db/CustomAssortSchemes/*.json` (`{trader key or id: TraderAssort}`; keys `prapor`, `mechanic`, ... from `TraderIds.TraderMap`, or an id) and merges each into a trader already loaded: `Items.AddRange` (so an offer it has already would be there twice), prices and levels set by offer id. So `package` (`cli/offers.package`) writes the project's assort there only for a base-game trader (`GameData.traders`), keyed by its id, less the offers the game's own `traders/<id>/assort.json` has (when the game data is an SPT install's; the bundled copy has no assorts, and `package` says every offer went in). A mod's own trader's assort isn't written again.

What the server does with a loaded quest (4.1 source): `QuestHelper.GetClientQuests` shows a quest with no start conditions to everyone (side comes from the quest config's lists, not the quest's `side`); accepting sends the description as the start message when there's no `startedMessageText`; `CompleteQuest` doesn't re-check conditions (the client does); `RewardHelper.ApplyRewards` handles each reward type.

## The 3D editor (`ui/view3d/`, `ui/zones_tab.py`)

- **Drawing**: a `QOpenGLWidget` with one GLSL 1.20 shader (runs from OpenGL 2.1 up, and on Qt's software renderer). The
  floor is coloured by height (2nd to 98th percentile, or up to the cut) and darkened by slope; zones are see-through
  boxes, fainter the bigger they are. Everything stays in Unity's axes: the camera builds its view from its own right,
  up and forward vectors, so nothing is mirrored. Drawing with alpha would make the widget's picture see-through, so
  the alpha channel is masked off while the 3D part is drawn.
- **The cut** (the height slider, `CutSlider`): the shader drops everything above it. Where it slices through walls they
  are drawn solid in `CAP_COLOUR`, two ways, as each covers what the other misses: the walls' outline at the cut
  (`Triangles.section`, the steep triangles crossing that height, made again when the cut moves: 10 to 30 ms on
  Customs) is what shows from straight above, where a wall's sides are edge on and most of the game's wall meshes
  have no bottom; at an angle, the inside of a cut wall shows, which is the back of its faces (`gl_FrontFacing`, with
  `glFrontFace(GL_CW)`: Unity's front faces go round clockwise). The slider's storeys are the heights with a floor
  under at least a quarter of the spots within 4 m of the middle of the view (`Floors.storeys_at`, about 5 ms); the
  view says where it looks once it stops moving (`view_moved`). The track spans the map, its lowest floor to 2.2 m
  above its highest (the navmesh's), and stays the same wherever the view looks. Floors high above everything else
  are left out (`Triangles.floor_range`: above a 10 m band with no floor, holding under 4% of the floor): Ground
  Zero's tall buildings have navmesh on their roofs from 82 m up to 347 m, which squeezed the rest of the map (all
  below 66 m) into the bottom 15% of the track; on Customs and Reserve it drops a stray patch or two.
- **The camera's target** stays on the map: zooming in moves it toward the point under the mouse, height and all, but
  zooming out keeps its height (moving away from a point above or below it sent it hundreds of metres off within a few
  notches, and the slider's track with it), and `keep_on_map` keeps it within the floor's bounds (and 100 m past its
  edges) after every pan and zoom, and for a map's remembered camera.
- **Memory**: a map's walls are read when it is first shown (and by the floor checks), placed (`walls.load`) and kept
  with what is worked out from them (the square index, the cut spans): about 450 MB for Lighthouse (terrain is 50 to 90 MB of a map's), more than 2 GB for every
  map. Importing numpy alone takes about 500 MB on a 16-thread computer (OpenBLAS's buffers for each thread): measure a
  map in a process that has imported it already. The tab keeps only the last `KEEP_WALLS` (3) maps' (`MapData.forget_walls`); going back to another reads its
  file again (about a second). The command line keeps every map it reads: it doesn't live long, and a check across
  maps would otherwise read the same walls again and again.
- **Loading a map** in the tab (`ZonesTab._read_map`) is `MapData.prepare`: the floor map, the walls (`walls.load`)
  and the floors' lookup (`Triangles.prepare`: what the first lookup would otherwise work out), each only if it isn't
  in memory, telling the loading panel the step and how far along the whole is. Lighthouse takes 4.5 s: 0.7 reading
  the floor map, 1.4 the walls, 2.4 the lookup; the first drawing after it sends the walls to the graphics card (0.2 s).
  It runs on the window's thread; the panel lets the window paint (not take clicks) every 50 ms, and the tab skips
  `view_moved` meanwhile (it would read the same map again, inside the first reading). The shares of each step
  (`prepare`'s 0.2 / 0.3 / 0.5, `walls.READ_SHARE`, `triangles.STANDABLE_SHARE`) keep the bar within about 15% of
  the time taken. The tab's first load (`_first_load`) waits until just after its show event: from inside it, the
  window hadn't drawn the tab yet, so the panel never appeared. The map shown first is `FIRST_MAP`, Factory (day): small
  and quick to read (unless `zones edit --map` or your zone file's first zone says another).
- **The overlay** (labels, handles, floor-check dots, compass) is drawn with QPainter after the 3D part. A whole-window
  `grab()` paints it under the 3D picture, so for screenshots use `view.grabFramebuffer()` (or paste it into the grab).
- **Which OpenGL**: Qt on its own picks its software renderer on some PCs whose graphics card works (it did on a PC with
  an NVIDIA and an AMD chip). `ui.view3d.choose_opengl` sets `QT_OPENGL=desktop` before the application is made
  (`main.py`, `zones edit`), or `software` with the setting `software_3d`; a `QT_OPENGL` already set wins.
- **Clicks and drags** are worked out on the CPU, not read back from the picture: `Triangles.pick` (a box test on every
  triangle, then Möller-Trumbore on the few left, in numpy: about 10 ms for Customs' 107 000 triangles), `ray_box` for
  zones (the smallest zone under the mouse wins), and `handles.Drag` (a face moves along its normal, the opposite one
  stays; Shift snaps). A zone's name comes first (`MapView.label_at`): it is drawn over everything and above its box,
  so from low down a click on it was over the floor or a zone behind, and far away the name is wider than the box.
  `MapView.labels()` lays the names out for both the drawing and the clicks, so they agree.
- **Item spawns** are `ViewZone`s with `pin`: a 0.3 m box, and a dot drawn over the picture that clicks and drags
  take within `HANDLE_PIXELS` (`MapView.pin_at`, first in `zone_at`), so a spawn can be picked from any distance. A
  selected spawn gets only lift and turn handles (`set_selected(handles=)`); where a handle and the dot overlap, the
  nearer to the mouse wins, and a handle that can't be dragged from this angle (lift, seen from straight above, where
  it isn't drawn either) gives way to moving the box.
- **The loot's dots** (`LootDots`, `MapView.set_loot`) are thousands, so they aren't pins: one buffer of points drawn by a small shader of their own (`gl_PointSize`, `gl_PointCoord`; 0.5 ms a frame for Streets' 9 400, where the pins' QPainter would take 800), twice: faintly without the depth test, so those behind walls show, then those in sight. `loot_at` picks with numpy, dots in sight first; `zone_at(loot=True)` is what a click uses, while a drag asks without it, so a dot in your zone doesn't stop you moving the zone. The Loot page hides the checks and takes their room; its lists ask for no height (`Ignored`), as a `QTabWidget` is as tall as its tallest page.
- **Undo**: a form field or a drag changes one entry of the file with `Document.watch` / `touch`; typing in one field
  is one step (`coalesce`). The main window counts the tab's documents (zone file and item spawn file) among its own
  (undo, the title's `*`, asking to save on close) and adds its zones to the quests' zone checks.

## Tests

- `tests/test_versions.py`: which SPT version is chosen, what differs between them, converting quests, a project's version, 5.0's loot, and the window changing version.
- `tests/test_map_geometry.py`: boxes, the navmesh, tile parsing, and the Unity layouts on a serialized file built in the test (`_serialized`).
- `tests/test_zones.py`: zone files, the rules, the checks, `make_zone` (on small maps written by `_map`), the game's version (`fake_game` writes an exe with only version blocks), files swapped in whole, and a live import of Labyrinth.
- `tests/test_cli.py`: the vanilla round trip, every command, shorthands, the money default, `usage`, `package`, and the server-free parts of `maps verify` and `check --server`.
- `tests/test_projects.py`: `project init` on a made-up WTT mod, a project's own game data, language and references, WTT custom items, `project show`.
- `tests/test_places_and_buildings.py`: the object index, `zones find`, and the building at a spot on a made-up map (a building turned 20 degrees with a storey, a roof, a tunnel under it and named rooms), through the commands too.
- `tests/test_walls.py`: mesh colliders, meshes (in the scene and in a .resS file), terrain colliders and their heightmaps, and the layer names on a serialized file built in the test; placing them (turned, mirrored, a box, a terrain with a hole), the terrain's ground within its tolerance, the walls file (and its progress), `Triangles.prepare`, floors on the tops, `Floors`, and the navmesh's height in a polygon that isn't flat.
- `tests/test_loot.py`: a made-up SPT install (`write_spt`): the spots, the chances against simulations of the server's draws, limits, the kept copy, missing files, and containers in a serialized file built in the test.
- `tests/test_loot_page.py`: the dots (clicks prefer those in sight, drags pass them, a real drawing), the Loot page (reading, a spot's items, the item search, copying), and spawns checked against the game's own.
- `tests/test_view3d_math.py`: triangles and picking, the camera (east right, north up from above; the ray under a pixel), the handles.
- `tests/test_view3d_view.py`: clicks and drags in the view (no OpenGL needed; a spawn's dot from far away), and real drawings in a separate process with Qt's software OpenGL (skipped where there is none): the floor and zones, and walls cut through drawn solid.
- `tests/test_cut_slider.py`: the height slider's stops above each storey, dragging (snapping, Shift), the keys and wheel, the heights its track spans.
- `tests/test_cli_composites.py`: `composites make` (from an item with mods, a copy, raw parts), list, show, remove, and an offer using a saved one.
- `tests/test_cli_questdata.py`: `onlyFor` and `dates` written, shown, updated, removed and built again unchanged; their checks; `package` writing them and copying images; `project init` naming them.
- `tests/test_cli_offers.py`: the `offers` commands, removing an offer's quest locks, and which offers `package` writes.
- `tests/test_cli_loot.py`: the `loot` commands on a made-up SPT install, with Settings > Loot's multipliers.
- `tests/test_cli_spawns.py`: the `spawns` commands, the spawn checks in `check` (with a made-up SPT install's loot), `project init` finding spawn files, `package` writing them.
- `tests/test_spawns.py`: item spawn files: reading (rtt2's shape too), new and changed entries, the map names WTT finds, the checks (clashes, alternatives, quest items, money, the floor).
- `tests/test_zones_tab.py`: the tab on a made-up map: placing, the form, dragging, undo, copying a game zone, saving, item spawns (placing, the form, dragging, a loose loot file, saving, a reference's spawns), the notice when the maps are from another game version, the loading panel's steps (and none for a map in memory, and shown on the first load once the tab is drawn), Factory (day) first, and the main window's checks seeing the tab's zones.
- Isolation: `conftest.py` points the reference list and `data/maps` at empty temp folders for every test; `test_cli.py`'s `plain_program` gives the app's default settings and no saved composite items.

## Known limits

- Building outlines still come from the navmesh's upper floors (not yet from the walls), so a building bots never walk upstairs can't be outlined, and one on a slope may be confused with the hill.
- Areas are a heuristic named after scenes, often in transliterated Russian. Room names are a heuristic too: each map names its rooms its own way.
- `maps/places.json` names only places that were checked (some of Reserve's so far).
- The game client reading a quest isn't checked beyond matching the base game's shapes, and WTT-CommonLib's quest loader isn't checked.
- Offers: `offers` doesn't change an offer's item or parts (remove it and add another), and `package` can't tell a base-game trader's offers from new ones without an SPT install's game data.
- Quest images: the command line doesn't make or check the picture itself, only that a file of the quest's image name is there.
- Composite items: `composites make` checks parts as the app does (`schema.assort.validate_composite`), not that a part fits its slot.
- Loot: the odds are for an unmodded server outside the seasonal events; items too big for what is left of a container are a little rarer than said; stationary weapons aren't shown.
