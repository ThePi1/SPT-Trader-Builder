"""The command line: make and check quests, quest zones, item spawns, trader offers and composite items, look things
up, import the maps and read the base game's loot, without the window.

Run from the src folder: ``python -m cli <command> ...`` (``python -m cli --help`` lists the commands). Every command
prints JSON. A command that fails prints {"error": ...} and exits with 1. Commands that change files only write
them with --write (otherwise they say what they would do). See cli/README.md.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

from core import lookup, versions
from maps import mapdata as M
from maps import zones as Z
from cli import questdata as QD
from cli import spawns as SP
from core.jsonio import read_json, write_json
from core.questtext import quest_label
from schema import assort as A
from schema import choices, registry, validate
from schema.common import Names
from schema.fields import REWARD_ITEMS
from schema.issues import ERROR

PROJECT_ENV = "TB_PROJECT"


class CommandError(Exception):
	pass


def out(data):
	sys.stdout.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _workspace(args):
	from cli.workspace import ProjectError, Workspace

	project = args.project or os.environ.get(PROJECT_ENV)
	try:
		return Workspace(project, maps_dir=args.maps, version=args.game_version)
	except ProjectError as e:
		raise CommandError(str(e)) from e


def _use_version(args, database=None, game=None):
	"""Work for the SPT version asked for, else the one of this SPT_Data/database or game folder, else the project's (or the
	app's). For the commands about a folder rather than a project."""
	if args.game_version:
		try:
			return versions.use(args.game_version)
		except versions.UnknownVersion as e:
			raise CommandError(str(e)) from e
	found = versions.detect(database) or (versions.of_client(M.game_version(game)) if game else None)
	return versions.use(found) if found is not None else _workspace(args).version


def _read_spec(path):
	try:
		return json.load(sys.stdin) if path == "-" else read_json(path)
	except (OSError, ValueError) as e:
		raise CommandError(f"Can't read the spec {path}: {e}") from e


# --- looking things up ----------------------------------------------------------------------------------

def cmd_find(args):
	ws = _workspace(args)
	kinds = None
	if args.kind:
		wanted = {k.strip() for k in args.kind.split(",")}
		aliases = {"map": lookup.MAP, "maps": lookup.MAP, "items": lookup.ITEM, "category": lookup.CATEGORY, "composite": lookup.PRESET, "my_composite": lookup.MINE}
		kinds = {aliases.get(k, k) for k in wanted}
		if "item" in wanted:
			kinds |= {lookup.REF_ITEM}
		if "quest" in wanted:
			kinds |= {lookup.REF_QUEST}
		if "trader" in wanted:
			kinds |= {lookup.REF_TRADER}
		bad = kinds - set(lookup.KIND_LABEL)
		if bad:
			raise CommandError(f"Unknown kind {', '.join(sorted(bad))}. Kinds: {', '.join(lookup.KIND_LABEL)}")
	rows = lookup.build_rows(ws.gamedata, quests=ws.quests.data, library=ws.library, references=ws.references)
	found = lookup.search(rows, args.text, kinds=kinds, limit=args.limit)
	out([{"id": r.id, "name": r.name, "kind": r.kind, "detail": r.detail} for r in found])


def _shorthands(kind=None):
	from cli.spec import SHORTHAND_SHARED, SHORTHANDS

	if kind is None:
		return [{"kind": k, "note": v["note"]} for k, v in SHORTHANDS.items()]
	if kind not in SHORTHANDS:
		raise CommandError(f"{kind} isn't a shorthand. Shorthands: {', '.join(SHORTHANDS)}")
	return {"kind": kind, "note": SHORTHANDS[kind]["note"], "keys": {**SHORTHANDS[kind]["keys"], **SHORTHAND_SHARED}}


def cmd_kinds(args):
	ws = _workspace(args)
	if args.group == "shorthand":
		out(_shorthands(args.kind))
		return
	if args.group and args.group not in registry.GROUPS and args.group != "quest":
		raise CommandError(f"The group must be one of: quest, shorthand, {', '.join(registry.GROUPS)}")
	if not args.group:
		found = {group: [{"kind": s.kind, "label": s.label, "common": s.common, "note": s.note} for s in registry.kinds(group)] for group in registry.GROUPS}
		found["shorthand"] = _shorthands()
		out(found)
		return
	if not args.kind and args.group != "quest":
		out([{"kind": s.kind, "label": s.label, "common": s.common, "used_in": list(s.vanilla_timing_use), "note": s.note} for s in registry.kinds(args.group)])
		return
	spec = registry.spec_for(args.group, args.kind or "quest")
	if args.group != "quest" and args.kind not in registry.specs(args.group):
		raise CommandError(f"{args.kind} isn't a {args.group} kind. Kinds: {', '.join(registry.specs(args.group))}")
	out({
		"kind": spec.kind, "label": spec.label, "note": spec.note, "used_in": list(spec.vanilla_timing_use),
		"fields": [_field_info(f, ws.gamedata) for f in spec.fields],
		"defaults": {k: v for k, v in spec.base.items() if k not in spec.managed},
		"zones": _zone_note(args.group, spec.kind),
	})


def _field_info(field, gamedata):
	info = {"key": field.key, "label": field.label, "kind": field.kind}
	for name in ("default", "ref", "minimum", "maximum", "help"):
		value = getattr(field, name)
		if value not in (None, "", ()):
			info[name] = value
	if field.required:
		info["required"] = True
	if field.advanced:
		info["advanced"] = True
	if field.categories:
		info["categories"] = True
	if field.choices and field.choices not in ("locations", "traders"):
		pairs = choices.resolve(field.choices, gamedata)
		info["choices"] = [v if str(v) == str(l) else {"value": v, "label": l} for v, l in pairs[:80]]
		if field.open:
			info["open"] = True
	elif field.choices == "locations":
		info["choices"] = "a map: its name (Customs) or key (bigmap); see `maps list`"
	if field.fields:
		info["fields"] = [_field_info(f, gamedata) for f in field.fields]
	if field.kind == REWARD_ITEMS:
		info["spec"] = "\"items\": [{\"item\": name or id, \"count\": n, \"foundInRaid\": bool}], or \"composite\": a composite item's name, or \"parts\": raw parts with \"target\""
	return info


def _zone_note(group, kind):
	rule = Z.accepts(group, kind)
	return None if rule is None else {"key": rule[0], "needs": rule[2]}


def cmd_usage(args):
	from cli import usage as U
	from cli.spec import _name_of

	ws = _workspace(args)
	if args.group not in ("task", "subtask", "reward", "quest"):
		raise CommandError("The group must be task, subtask, reward or quest.")
	kind = args.kind or "quest"
	if args.group != "quest" and kind not in registry.specs(args.group):
		raise CommandError(f"{kind} isn't a {args.group} kind. Kinds: {', '.join(registry.specs(args.group))}")
	pairs = U.items_of(ws.gamedata.vanilla_quests, args.group, kind)
	wheres = [U.parse_where(w) for w in args.where or []]
	pairs = U.keep(pairs, wheres, args.group, kind)
	result = {"group": args.group, "kind": kind, "found": len(pairs), "in": "the base game's quests"}
	if wheres:
		result["where"] = args.where
	if not args.field:
		result["fields"] = U.fields(pairs, args.group, kind)
		pseudo = {name: words for (g, k, name), (_f, words) in U.PSEUDO.items() if (g, k) == (args.group, kind)}
		if pseudo:
			result["worked_out"] = pseudo
		result["note"] = "Give a field (a dotted path like counter.conditions.0.target) for all its values and quests that use them."
		out(result)
		return
	rows, missing, distinct = U.histogram(pairs, args.field, args.group, kind, args.limit)
	names = Names(ws.gamedata)
	for row in rows:
		value = row["value"]
		if isinstance(value, str) and value:
			name = _name_of(value, names, ws)
			if name:
				row["name"] = name
		elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
			found = [_name_of(v, names, ws) for v in value]
			if any(found):
				row["names"] = [n or v for n, v in zip(found, value)]
	result.update(field=args.field, values=distinct, without=missing, top=rows)
	out(result)


# --- quests ---------------------------------------------------------------------------------------------

def _find_quest(ws, text):
	quests = ws.quests.data
	if text in quests:
		return text
	named = [qid for qid, q in quests.items() if isinstance(q, dict) and quest_label(q, "").lower() == text.lower()]
	if len(named) == 1:
		return named[0]
	if named:
		raise CommandError(f"{len(named)} quests are called '{text}': {', '.join(named)}. Use the id.")
	raise CommandError(f"The quests file has no quest '{text}'.")


def cmd_quest_list(args):
	ws = _workspace(args)
	names = Names(ws.gamedata)
	rows = []
	for qid, q in ws.quests.data.items():
		if not isinstance(q, dict):
			continue
		rows.append({
			"id": qid, "name": quest_label(q, ""), "title": ws.locale.data.get(f"{qid} name", ""),
			"trader": names.trader(q.get("traderId", "")), "location": names.location(q.get("location", "")),
			"conditions": sum(len(v) for v in (q.get("conditions") or {}).values() if isinstance(v, list)),
			"rewards": sum(len(v) for v in (q.get("rewards") or {}).values() if isinstance(v, list)),
		})
	out(rows)


def cmd_quest_show(args):
	from cli.spec import describe_quest

	ws = _workspace(args)
	try:
		quest_id = _find_quest(ws, args.quest)
		quest, locale, source = ws.quests.data[quest_id], None, "the quests file"
	except CommandError:
		quest_id, quest, locale, source = _other_quest(ws, args.quest)
	shown = quest if args.raw else describe_quest(quest, ws, locale)
	if not args.raw and source != "the quests file":
		shown = {"from": source, **shown}
	if args.out:
		write_json(args.out, shown)  # (UTF-8, as `quest update` reads it: a shell redirect may write another encoding)
		out({"written": str(Path(args.out).resolve()), "id": quest_id})
	else:
		out(shown)


def _other_quest(ws, text):
	"""(id, quest, its text, where it is from) of a base-game or reference quest, by id or name, to read: for looking at
	how a quest like the one being made is put together."""
	found = {}
	for qid, quest in ws.gamedata.vanilla_quests.items():
		found[qid] = (quest, ws.gamedata.locale, "the base game", ws.gamedata.quest_name(qid))
	reference_text = {k: v for k, (v, _f) in ws.references.locale_entries().items()}
	for qid, (quest, name) in ws.references.quest_data().items():
		found.setdefault(qid, (quest, reference_text, f"the reference file {name}", quest_label(quest, "")))
	if text in found:
		quest, locale, source, _n = found[text]
		return text, quest, locale, source
	named = [qid for qid, (quest, _l, _s, title) in found.items() if text.lower() in (title.lower(), str(quest_label(quest, "")).lower())]
	if len(named) == 1:
		quest, locale, source, _n = found[named[0]]
		return named[0], quest, locale, source
	if named:
		raise CommandError(f"{len(named)} quests are called '{text}': {', '.join(named)}. Use the id.")
	raise CommandError(f"No quest '{text}' in the quests file, the base game or the reference files.")


def _specs(data):
	if isinstance(data, dict) and isinstance(data.get("quests"), list):
		return data["quests"]
	return data if isinstance(data, list) else [data]


def cmd_quest_add(args, replace=False):
	from cli.spec import Resolver, SpecError, apply_quest, build_quest
	from core.ids import new_id

	ws = _workspace(args)
	specs = _specs(_read_spec(args.spec))
	if not all(isinstance(s, dict) for s in specs):
		raise CommandError("A spec file holds a quest spec (an object), a list of them, or {\"quests\": [...]}.")
	if replace:
		missing = [s.get("id") for s in specs if s.get("id") not in ws.quests.data]
		if missing:
			raise CommandError(f"quest update changes quests that are in the quests file; not there: {', '.join(str(m) for m in missing)}")
	ids = [s.get("id") or new_id() for s in specs]
	resolver = Resolver(ws, batch=[(qid, s.get("name", "")) for qid, s in zip(ids, specs)])
	built, problems = [], []
	for qid, spec in zip(ids, specs):
		try:
			built.append(build_quest(spec, ws, resolver, qid))
		except SpecError as e:
			label = spec.get("name") or qid
			problems += [f"{label}: {p}" for p in e.problems]
	if problems:
		out({"error": "The spec has problems; nothing was changed.", "problems": problems})
		return 1
	try:
		for (quest, texts, locks), spec in zip(built, specs):
			apply_quest(ws, quest, texts, locks, replace=replace)
			QD.apply(ws, quest["_id"], *QD.parse(spec), replace=replace)
	except SpecError as e:
		raise CommandError("; ".join(e.problems)) from e
	result = {"quests": [{"id": q["_id"], "name": quest_label(q, "")} for q, _t, _l in built]}
	result["problems"] = _issues(ws, only={q["_id"] for q, _t, _l in built})
	locks = [{"section": s, "offer": o, "quest": q} for _q, _t, ls in built for s, o, q in ls]
	if locks:
		result["locks"] = locks
	result["written"] = ws.save() if args.write else []
	if not args.write:
		result["note"] = "Nothing was written: run it again with --write to save."
		if args.show:
			from schema import locale as L

			result["json"] = {q["_id"]: q for q, _t, _l in built}
			result["locale"] = {k: ws.locale.data[k] for q, _t, _l in built for k, _w in L.keys_for_quest(q, optional=True) if k in ws.locale.data}
	return _finish(result)


def cmd_quest_convert(args):
	"""Make the project's quests fit its SPT version (schema.convert); text they carried themselves goes in the locale."""
	from schema.convert import convert_quests

	ws = _workspace(args)
	quests, texts, changed = convert_quests(ws.quests.data)
	own = texts.get(ws.language) or texts.get("en") or {}
	new_text = {key: text for key, text in own.items() if text and not ws.locale.data.get(key)}
	if changed:
		ws.quests.replace("Convert quests", quests)
	if new_text:
		ws.locale.change("Add the quests' own text", lambda data: data.update(new_text))
	result = {
		"version": ws.version.key,
		"converted": [{"id": qid, "name": quest_label(quests[qid], ""), "changes": what} for qid, what in changed.items()],
		"unchanged": len(quests) - len(changed), "text_added": len(new_text),
	}
	result["written"] = ws.save() if args.write else []
	if changed and not args.write:
		result["note"] = "Nothing was written: run it again with --write to save."
	return _finish(result)


def cmd_quest_update(args):
	return cmd_quest_add(args, replace=True)


def cmd_quest_remove(args):
	ws = _workspace(args)
	quest_id = _find_quest(ws, args.quest)
	quest = ws.quests.data[quest_id]
	ws.quests.change("Remove quest", lambda data: data.pop(quest_id))
	removed_text = []
	if args.text:
		from schema import locale as L

		keys = [k for k, _w in L.keys_for_quest(quest, optional=True)]
		removed_text = [k for k in keys if k in ws.locale.data]
		ws.locale.change("Remove text", lambda data: [data.pop(k) for k in removed_text])
	removed_locks = []
	if ws.questassort is not None:
		for section in A.QUEST_LOCKS:
			for offer, qid in list((ws.questassort.data.get(section) or {}).items()):
				if qid == quest_id:
					removed_locks.append({"section": section, "offer": offer})
		ws.questassort.change("Remove locks", lambda data: [data[l["section"]].pop(l["offer"]) for l in removed_locks])
	result = {"removed": quest_id, "text": removed_text, "locks": removed_locks}
	side_and_dates = QD.forget(ws, quest_id)
	if side_and_dates:
		result["side_and_dates"] = side_and_dates
	result["written"] = ws.save() if args.write else []
	if not args.write:
		result["note"] = "Nothing was written: run it again with --write to save."
	return _finish(result)


# --- checking -------------------------------------------------------------------------------------------

def _issues(ws, only=None):
	"""Every problem in the workspace's files as dicts: {level, file, where, path, message}."""
	zones = ws.zone_index()
	found = []
	names = Names(ws.gamedata, {qid: quest_label(q, "") for qid, q in ws.quests.data.items() if isinstance(q, dict)})
	for issue in validate.validate_quests(ws.quests.data, ws.locale.data, ws.gamedata, zones):
		if only is not None and (not issue.path or issue.path[0] not in only):
			continue
		found.append(_issue(issue, "quests", _where(ws, issue.path, names)))
	if only is None:
		if ws.assort is not None:
			found += [_issue(i, "assort") for i in A.validate_assort(ws.assort.data)]
		if ws.questassort is not None:
			known = set(ws.quests.data)
			found += [_issue(i, "questassort") for i in A.validate_questassort(
				ws.questassort.data, ws.assort.data if ws.assort is not None else None, known,
				lambda q: q in known or ws.gamedata.knows_quest(q),
			)]
			if ws.assort is not None:
				found += [_issue(i, "questassort") for i in A.lock_problems(ws.quests.data, ws.questassort.data, ws.assort.data, ws.trader_id or None)]
	elif ws.questassort is not None and ws.assort is not None:
		found += [
			_issue(i, "questassort") for i in A.lock_problems(ws.quests.data, ws.questassort.data, ws.assort.data, ws.trader_id or None)
			if len(i.path) > 1 and (i.path[1] in only or ws.questassort.data.get(i.path[0], {}).get(i.path[1]) in only)
		]
	found += [p for p in QD.image_problems(ws) if only is None or p["path"][0] in only]
	found += [p for p in QD.problems(ws) if only is None or p.get("quest") in only]
	return found


def _issue(issue, file, where=""):
	entry = {"level": issue.level, "file": file, "path": list(issue.path), "message": issue.message}
	if where:
		entry["where"] = where
	return entry


def _where(ws, path, names):
	"""Words for where in the quests a problem is: the quest's name > the condition or reward > the field."""
	if not path or path[0] not in ws.quests.data:
		return ""
	quest = ws.quests.data[path[0]]
	words = [quest_label(quest, path[0]) if isinstance(quest, dict) else str(path[0])]
	node, group = quest, None
	for i, part in enumerate(path[1:], 1):
		try:
			node = node[part]
		except (KeyError, IndexError, TypeError):
			break
		if path[i - 1:i] == ("conditions",) or (i >= 2 and path[i - 2] == "conditions"):
			group = "task"
		if i >= 2 and path[i - 2] == "rewards":
			group = "reward"
		if i >= 2 and path[i - 2] == "counter":
			group = "subtask"
		if isinstance(node, dict) and group and isinstance(part, int):
			spec = registry.spec_of(node, group)
			words.append(spec.summary(node, names) if spec.summary else spec.label)
	return " > ".join(words)


def _all_problems(ws, server=False, spt=None, notes=None):
	"""(problems, zone files, the server check's report or None) for every file of the project. notes, a list, is told
	what couldn't be checked."""
	found = _issues(ws)
	zone_files = []
	index = ws.zone_index()
	for path in ws.zone_file_paths():
		zone_files.append(str(path))
		for problem in index.problems.get(path.name, []):
			found.append({"level": problem.level, "file": path.name, "path": list(problem.path), "message": problem.message})
		for zone in [z for z in index.zones if z.source == path.name]:
			errors, warnings = Z.check_zone(zone, index)
			for level, texts in ((ERROR, errors), ("warning", warnings)):
				for text in texts:
					found.append({"level": level, "file": path.name, "where": f"zone {zone.id} ({zone.location})", "message": text})
	found += SP.problems(ws, notes if notes is not None else [])
	report = None
	if server:
		from cli import servercheck

		quests_path = ws.path("quests")
		if quests_path is None or not quests_path.is_file():
			raise CommandError("--server checks the saved quests file: the project names none, or it hasn't been written yet.")
		runtime = servercheck.find_runtime(ws, spt)
		if runtime is None:
			raise CommandError(
				"--server needs an SPT install's SPT_Runtime folder (with SPTarkov.Server.Core.dll): give --spt, set \"spt\" or "
				"\"game\" in the project file, or set SPT_RUNTIME."
			)
		report = servercheck.run(quests_path, ws.path("locale"), runtime)
		report["runtime"] = str(runtime)
		found += servercheck.problems(report)
	return found, zone_files, report


def cmd_check(args):
	ws = _workspace(args)
	notes = []
	found, zone_files, report = _all_problems(ws, args.server, args.spt, notes)
	index = ws.zone_index()
	summary = {
		"errors": sum(1 for f in found if f["level"] == ERROR), "warnings": sum(1 for f in found if f["level"] != ERROR),
		"maps_imported": index.game_maps, "zone_files": zone_files,
	}
	if ws.spawns is not None:
		summary["spawn_file"] = str(ws.path("spawns"))
	if notes:
		summary["notes"] = notes
	if report is not None:
		summary["server"] = {k: report[k] for k in ("ok", "quests", "locale_entries", "runtime") if k in report}
	sources = ws.sources()
	summary["game_data"] = f"{sources['database']} (from {sources['database_from']})"
	if not index.game_maps:
		summary["note"] = "No maps imported, so zone ids that aren't in a zone file aren't checked: run `maps import`."
	out({"summary": summary, "problems": found[: args.limit] if args.limit else found})
	return 1 if args.strict and summary["errors"] else 0


def cmd_project_init(args):
	from cli import project as P

	ws = _workspace(args)
	try:
		projects, notes = P.init(args.mod, args.out, args.language, args.game, ws.gamedata.trader_name, args.trader)
	except (ValueError, OSError) as e:
		raise CommandError(str(e)) from e
	result = {"projects": [{"file": str(path), "config": config, "notes": n} for path, (config, n) in projects.items()], "notes": notes}
	if args.write:
		written, kept = [], []
		for path, (config, _n) in projects.items():
			if path.exists() and not args.replace:
				kept.append(str(path))
				continue
			path.parent.mkdir(parents=True, exist_ok=True)
			write_json(path, config)
			written.append(str(path))
		result["written"] = written
		if kept:
			result["kept"] = kept
			result["note"] = "Project files already there were kept: add --replace to write them again."
	else:
		result["note"] = "Nothing was written: run it again with --write to write these project files."
	out(result)


def cmd_project_show(args):
	from cli import servercheck

	ws = _workspace(args)
	files = {}
	for key in ("quests", "locale", "assort", "questassort", "zones", "spawns", "questside", "questtime"):
		path = ws.path(key)
		if path is not None:
			files[key] = {"path": str(path), "exists": path.is_file()}
	refs = ws.references
	refs.read_all()
	kinds = {}
	for ref in refs.files:
		kinds[ref.kind or "unreadable"] = kinds.get(ref.kind or "unreadable", 0) + 1
	index = ws.zone_index()
	runtime = servercheck.find_runtime(ws)
	result = {
		"project": str(ws.project_path) if ws.project_path else None, "trader": ws.trader_id or None, "files": files,
		**ws.sources(), "reference_kinds": kinds,
		"zone_files": [str(p) for p in ws.zone_file_paths()], "maps": {"folder": str(index.maps_dir), "imported": index.game_maps},
		"game": str(ws.path("game")) if ws.path("game") else None, "spt_runtime": str(runtime) if runtime else None,
	}
	unread = [str(ref.path) for ref in refs.files if ref.kind is None]
	if unread:
		result["unreadable_references"] = unread[:20]
	out(result)


def cmd_package(args):
	from cli import package as P

	ws = _workspace(args)
	found, _zone_files, _report = _all_problems(ws)
	errors = [f for f in found if f["level"] == ERROR]
	files, zones, notes = P.plan(ws, args.out)
	if not files:
		raise CommandError("The project has nothing to package: no quests, item spawns or new offers for a base-game trader.")
	result = {
		"folder": str(Path(args.out).resolve()), "files": [str(p) for p in files], "zones": zones, "notes": notes,
		"errors": len(errors), "warnings": len(found) - len(errors),
	}
	if errors and not args.force:
		result["problems"] = errors[:20]
		result["note"] = "The project has errors (see `check`), so nothing was written: fix them, or add --force."
		out(result)
		return 1
	if args.write:
		for path, data in files.items():
			path.parent.mkdir(parents=True, exist_ok=True)
			if isinstance(data, Path):
				QD.write({path: data})  # (an image: copied)
			else:
				write_json(path, data)
		result["written"] = True
	else:
		result["note"] = "Nothing was written: run it again with --write to write these files."
	out(result)
	return 0


# --- maps and zones -------------------------------------------------------------------------------------

def _maps_dir(args):
	return M.maps_dir(args.maps)


def cmd_maps_import(args):
	game = args.game
	if not game:
		ws = _workspace(args)
		game = str(ws.path("game") or "") or None
	if not game:
		raise CommandError("Give the game's folder (the one with EscapeFromTarkov_Data), or set \"game\" in the project file.")
	_use_version(args, game=game)
	locations = [M.location_key(l) or l for l in args.only.split(",")] if args.only else None
	progress = (lambda text: sys.stderr.write(text + "\n")) if args.verbose else None
	try:
		summary = M.import_maps(game, _maps_dir(args), locations, progress)
	except (OSError, M.WrongVersion) as e:
		raise CommandError(str(e)) from e
	out({"game_version": versions.current().key, "imported": summary, "folder": str(_maps_dir(args))})


def cmd_maps_verify(args):
	"""Check the imported maps against the game's own quests and achievements: every zone they use should be found, on
	the quest's map and of the kind its condition needs. Run after importing a new game version."""
	from core.gamedata import GameData

	folder = Path(args.database) if args.database else None
	if folder is None:
		from core.settings import Settings

		folder = Settings.load().resolve("database_folder")
	_use_version(args, folder)
	gamedata = GameData(folder, "en", versions.current().database if folder is None else None)
	index = Z.ZoneIndex(_maps_dir(args))
	if not index.game_maps:
		raise CommandError("No maps are imported: run `maps import` first.")
	quests = gamedata.vanilla_quests
	achievements = gamedata.achievements or []
	as_quests = {}
	for entry in achievements if isinstance(achievements, list) else []:
		conditions = entry.get("conditions") or {}
		as_quests[entry.get("id", "")] = {
			"_id": entry.get("id", ""), "QuestName": entry.get("id", ""), "location": "any",
			"conditions": {"AvailableForFinish": conditions.get("availableForFinish") or [], "AvailableForStart": [], "Fail": conditions.get("fail") or []},
		}
	found = []
	for source, data in (("quest", quests), ("achievement", as_quests)):
		for issue in Z.zone_issues(data, index):
			item = data.get(issue.path[0], {})
			found.append({"level": issue.level, source: quest_label(item, issue.path[0]), "message": issue.message})
	uses = sum(_zone_uses(q) for q in list(quests.values()) + list(as_quests.values()))
	out({
		"database": str(folder or gamedata.fallback_dir), "maps": index.game_maps, "zone_uses": uses,
		"problems": found, "note": "A few base-game quests name zones the game itself doesn't have; they show up here too.",
	})
	return 1 if args.strict and any(f["level"] == ERROR for f in found) else 0


def _zone_uses(quest):
	count = 0
	for tasks in (quest.get("conditions") or {}).values():
		for task in tasks if isinstance(tasks, list) else []:
			for item, group in [(task, "task")] + [(s, "subtask") for s in (task.get("counter") or {}).get("conditions") or []]:
				rule = Z.accepts(group, item.get("conditionType"))
				if rule:
					value = item.get(rule[0])
					count += len(value) if isinstance(value, list) else (1 if value else 0)
	return count


def cmd_maps_list(args):
	"""What is imported, from which game version; "game_now" when the game (the project's, else the one the map came
	from) has another version now."""
	try:
		game = _workspace(args).path("game")  # (this also says which SPT version the maps are of)
	except CommandError:
		game = None
	folder = _maps_dir(args)
	from core.gamedata import location_ids

	ids = location_ids()
	maps = {location: M.MapData.load(location, folder) for location in M.imported(folder)}
	newer = {}  # {location: what the game is now, for the maps not from it}
	for game_dir in {game} if game else {m.record.get("source") for m in maps.values()} - {None}:
		now, older = M.older_maps({k: m.record for k, m in maps.items() if game or m.record.get("source") == game_dir}, game_dir)
		newer.update({k: f"{now} (in {game_dir}): import the maps again" for k in older})
	rows = []
	for location in M.map_scenes():
		row = {"map": location, "id": ids.get(location, ""), "imported": False}
		if location in maps:
			m = maps[location]
			row.update(
				imported=True, zones=len(m.zones), areas=len(m.areas), when=m.record.get("imported"), source=m.record.get("source"),
				game_version=m.record.get("game_version"),
			)
			if location in newer:
				row["game_now"] = newer[location]
		rows.append(row)
	out(rows)


def _point(text, size=2):
	try:
		values = [float(v) for v in text.split(",")]
	except ValueError as e:
		raise CommandError(f"'{text}' isn't numbers separated by commas") from e
	if len(values) < size:
		raise CommandError(f"'{text}' needs {size} numbers (x,z{',y' if size == 3 else ''})")
	return values


def _index(args, ws=None):
	ws = ws or _workspace(args)
	return ws, ws.zone_index()


def _map_of(args, ws):
	"""The map's key (bigmap) for --map given as a key or a name (Customs)."""
	from cli.spec import Resolver

	try:
		return Resolver(ws).map_key(args.map)
	except ValueError as e:
		raise CommandError(str(e)) from e


def cmd_zones_list(args):
	ws, index = _index(args)
	zones = index.on(_map_of(args, ws)) if args.map else list(index.zones)
	if args.kind:
		zones = [z for z in zones if z.kind == args.kind]
	if args.source:
		zones = [z for z in zones if (z.source == Z.GAME) == (args.source == "game")]
	if args.id:
		zones = [z for z in zones if args.id.lower() in z.id.lower()]
	if args.near:
		x, z = _point(args.near)[:2]
		zones = [zone for zone in zones if ((zone.box.center[0] - x) ** 2 + (zone.box.center[2] - z) ** 2) ** 0.5 <= args.radius]
	out([z.as_dict() for z in zones[: args.limit]])


def cmd_zones_at(args):
	ws, index = _index(args)
	key = _map_of(args, ws)
	x, z = _point(args.point)[:2]
	result = {"map": key, "x": x, "z": z}
	if key in index.game_maps:
		m = index.map(key)
		floors = m.floors.floors_at(x, z)
		result["floors"] = floors
		if not floors:
			result["floors_nearby"] = sorted(set(round(h, 2) for h in Z.floors_around(m.floors, x, z)))
		result["areas"] = [a["name"] for a in m.areas if a["min"][0] <= x <= a["max"][0] and a["min"][2] <= z <= a["max"][2]]
	else:
		result["note"] = f"{key} hasn't been imported: run `maps import` for floors and the game's zones."
	y = args.y if args.y is not None else (result.get("floors") or [0.0])[0]
	result["inside"] = [zone.as_dict() for zone in index.on(key) if zone.box.contains((x, y + 1.0, z), margin=0.9)]
	result["nearby"] = [dict(zone.as_dict(), distance=d) for d, zone in Z.nearby(index, key, (x, y + 1.0, z), args.radius)][: args.limit]
	out(result)


def _imported(index, key):
	if key not in index.game_maps:
		raise CommandError(f"{key} hasn't been imported: run `maps import` first.")
	return index.map(key)


def _spot(args, index, key):
	"""(x, z) from --at, or from --place (the best match of `zones find` on the map)."""
	if getattr(args, "place", None):
		from maps import places as P

		found = P.find(index, args.place, key, limit=1)
		if not found:
			raise CommandError(f"No place called '{args.place}' is known on {key}: try `zones find`.")
		at = found[0]["at"]
		return (at[0], at[-1])
	if not args.at:
		raise CommandError("Give --at x,z or --place <name>.")
	return tuple(_point(args.at)[:2])


def _next_step(found):
	at = found.get("at")
	if not at:
		return None
	return f"zones building --map {found['map']} --at={at[0]},{at[-1]}"


def cmd_zones_find(args):
	from maps import places as P

	ws, index = _index(args)
	key = _map_of(args, ws) if args.map else None
	if not index.game_maps:
		raise CommandError("No maps are imported: run `maps import` first.")
	found = P.find(index, args.text, key, args.limit)
	for f in found:
		step = _next_step(f)
		if step:
			f["next"] = step
	result = {"found": found}
	maps = [key] if key else index.game_maps
	if any(index.map(k).objects is None for k in maps):
		result["note"] = "Some maps were imported before objects were indexed, so only their areas and the named places are searched: run `maps import` again."
	if not found:
		result["note"] = "Nothing matches. Try another word (the game often names places in transliterated Russian: `zones areas`), or `zones objects`."
	out(result)


def cmd_zones_building(args):
	from maps import buildings as B

	ws, index = _index(args)
	key = _map_of(args, ws)
	m = _imported(index, key)
	x, z = _spot(args, index, key)
	result = B.building_at(m, x, z, args.radius, args.margin)
	if "zone" in result:
		zone = result["zone"]
		result["zone"]["command"] = (
			f"zones make --map {key} --id <id> --kind visit --at={zone['at']} --size {zone['size']} --yaw {zone['yaw']}"
			f"  (or: zones make --map {key} --id <id> --kind visit --at={x},{z} --building)"
		)
	if args.picture:
		from cli.render import render
		from maps import geometry as G

		shown = list(index.on(key))
		center, radius = (x, z), args.radius / 2
		if "outline" in result:
			o, zone = result["outline"], result["zone"]
			size = [float(v) for v in zone["size"].split(",")]
			box = G.Box((o["center"][0], (zone["bottom"] + zone["top"]) / 2, o["center"][1]), size, G.yaw_rotation(zone["yaw"]))
			shown.append(Z.Zone("building", key, M.VISIT, box, "(new)"))
			center, radius = tuple(o["center"]), max(size[0], size[2]) / 2 + 8
		render(args.picture, m.navmesh, shown, center, radius, floor=args.floor, areas=m.areas)
		result["picture"] = str(Path(args.picture).resolve())
	out(result)


def cmd_zones_make(args):
	ws, index = _index(args)
	key = _map_of(args, ws)
	point = _point(args.at)
	x, z = point[0], point[1]
	y = point[2] if len(point) > 2 else args.y
	size = _point(args.size, 3) if args.size else (4.0, 3.0, 4.0)
	yaw = args.yaw if args.yaw is not None else 0.0
	building = None
	if args.building:
		from maps import buildings as B

		building = B.building_at(_imported(index, key), x, z, margin=args.margin)
		if "zone" not in building:
			raise CommandError("No building outline was found here: " + " ".join(building.get("notes", [])))
		bx, bz, by = (float(v) for v in building["zone"]["at"].split(","))
		x, z, y = bx, bz, by if y is None else y
		size = _point(args.size, 3) if args.size else [float(v) for v in building["zone"]["size"].split(",")]
		yaw = args.yaw if args.yaw is not None else building["zone"]["yaw"]
	try:
		record, zone, notes = Z.make_zone(index, args.id, key, args.kind, x, z, y, size, yaw, args.name, args.slope)
	except ValueError as e:
		raise CommandError(str(e)) from e
	index.add([zone])
	errors, warnings = Z.check_zone(zone, index)
	result = {"zone": record, "notes": notes + Z.zone_notes(zone, index), "errors": errors, "warnings": warnings}
	if building is not None:
		result["building"] = {k: building[k] for k in ("outline", "storeys") if k in building}
		result["notes"] = notes + [n for n in building.get("notes", []) if "below the ground" in n]
	if args.picture:
		from cli.render import render

		m = index.map(zone.location)
		standing = zone.box.center[1] - zone.box.size[1] / 2 + Z.SINK  # (the floor it stands on)
		radius = args.radius if not args.building else max(args.radius, max(zone.box.size[0], zone.box.size[2]) / 2 + 8)
		render(args.picture, m.navmesh, index.on(zone.location), (x, z), radius, highlight=(zone.id,), areas=m.areas, floor=standing if args.one_floor else None)
		result["picture"] = str(Path(args.picture).resolve())
	if args.write:
		path = Path(args.file) if args.file else ws.path("zones")
		if path is None:
			raise CommandError("Say which zone file to write to: --file, or \"zones\" in the project file.")
		if errors and not args.force:
			raise CommandError("The zone has errors, so it wasn't written (add --force to write it anyway): " + "; ".join(errors))
		try:
			Z.add_to_zone_file(path, record, replace=args.replace)
		except ValueError as e:
			raise CommandError(str(e)) from e
		result["written"] = str(path)
	else:
		result["note"] = "Nothing was written: add --write to add it to the project's zone file (or --file)."
	out(result)


def cmd_zones_check(args):
	ws, index = _index(args)
	files = [Path(f) for f in args.files] if args.files else ws.zone_file_paths()
	if not files:
		raise CommandError("No zone files: give some, or set \"zones\" / \"zone_files\" in the project file.")
	results = []
	for path in files:
		if path.name not in {Path(p).name for p in ws.zone_file_paths()}:
			index.add_file(path)
		for problem in index.problems.get(path.name, []):
			results.append({"file": path.name, "level": problem.level, "where": list(problem.path), "message": problem.message})
		for zone in [z for z in index.zones if z.source == path.name]:
			errors, warnings, notes = *Z.check_zone(zone, index), Z.zone_notes(zone, index)
			if errors or warnings or notes or args.all or args.rooms:
				entry = {"file": path.name, "zone": zone.id, "map": zone.location, "errors": errors, "warnings": warnings}
				if notes:
					entry["notes"] = notes
				if args.rooms:
					entry["covers"] = _covers(index, zone)
				results.append(entry)
	out({"maps_imported": index.game_maps, "results": results})


def _covers(index, zone):
	"""The rooms (named objects) inside a zone, and the floor heights it spans, for `zones check --rooms`."""
	from maps import buildings as B

	if zone.location not in index.game_maps:
		return {"note": f"{zone.location} isn't imported."}
	m = index.map(zone.location)
	rooms = B.rooms_covered(m.objects, zone.box)
	_hits, _total, heights = m.navmesh.floor_in_box(zone.box)
	smallest = min(B.MIN_STOREY, zone.box.size[0] * zone.box.size[2] * 0.3)  # (a small zone's floor is all one storey)
	covers = {"floors": [s["height"] for s in B.storeys_of(heights, 0.25, smallest)]}
	if heights:
		covers["floor_range"] = [round(min(heights), 2), round(max(heights), 2)]  # (a slope has no one storey)
	if rooms is None:
		covers["note"] = "The map was imported before objects were indexed: run `maps import` again for its rooms."
	else:
		covers["storeys_named"] = sorted({r["floor"] for r in rooms if r["floor"] is not None})
		covers["rooms"] = [r["name"] for r in rooms][:60]
	return covers


def cmd_zones_edit(args):
	"""Open the Zones window: the project's zone file (or --file) and item spawn file (or --spawns) on a 3D view of the maps."""
	ws = _workspace(args)
	from ui.view3d import choose_opengl

	choose_opengl(bool(getattr(ws.settings, "software_3d", False)))
	from PySide6.QtWidgets import QApplication

	from core.documents import Document
	from ui.zones_tab import ZonesTab, ZonesWindow

	app = QApplication.instance() or QApplication([])
	path = Path(args.file) if args.file else ws.path("zones")
	others = [p for p in ws.zone_file_paths() if path is None or p != path.resolve()]
	tab = ZonesTab(ws.settings, ws.references, dict(choices.get("map_keys", ws.gamedata)), ws.maps_dir, others, ws.path("game"), gamedata=ws.gamedata)
	if path is not None and path.is_file():
		tab.open_file(path)
	elif path is not None:
		tab.set_document(Document([], path))  # (made when first saved)
	spawns = Path(args.spawns) if args.spawns else ws.path("spawns")
	if spawns is not None and spawns.is_file():
		tab.open_spawn_file(spawns)
	elif spawns is not None:
		tab.set_spawn_document(Document({}, spawns))
	tab.start_map = _map_of(args, ws) if args.map else None
	window = ZonesWindow(tab)
	window.show()
	app.exec()
	spawn_count = sum(len(v) for v in tab.spawn_doc.data.values() if isinstance(v, list)) if isinstance(tab.spawn_doc.data, dict) else 0
	out({
		"file": str(tab.doc.path) if tab.doc.path else None, "zones": len(tab.doc.data), "unsaved": tab.doc.dirty,
		"spawn_file": str(tab.spawn_doc.path) if tab.spawn_doc.path else None, "spawns": spawn_count, "spawns_unsaved": tab.spawn_doc.dirty,
	})


def cmd_zones_render(args):
	ws, index = _index(args)
	key = _map_of(args, ws)
	if key not in index.game_maps:
		raise CommandError(f"{key} hasn't been imported: run `maps import` first.")
	from cli.render import render

	m = index.map(key)
	if args.at:
		x, z = _point(args.at)[:2]
	elif args.zone:
		found = [zone for zone in index.on(key) if zone.id == args.zone]
		if not found:
			raise CommandError(f"No zone '{args.zone}' on {key}.")
		x, z = found[0].box.center[0], found[0].box.center[2]
	else:
		(x0, _y0, z0), (x1, _y1, z1) = m.navmesh.bounds()
		x, z = (x0 + x1) / 2, (z0 + z1) / 2
	highlight = tuple(args.highlight.split(",")) if args.highlight else ((args.zone,) if args.zone else ())
	path = render(args.out, m.navmesh, index.on(key), (x, z), args.radius, args.size, args.floor, highlight, not args.no_labels, m.areas)
	out({"picture": str(Path(path).resolve()), "center": [x, z], "radius": args.radius})


def cmd_areas(args):
	ws, index = _index(args)
	key = _map_of(args, ws)
	if key not in index.game_maps:
		raise CommandError(f"{key} hasn't been imported: run `maps import` first.")
	areas = index.map(key).areas
	if args.text:
		areas = [a for a in areas if args.text.lower() in a["name"].lower()]
	out([dict(a, center=[round((a["min"][i] + a["max"][i]) / 2, 1) for i in range(3)]) for a in areas])


def cmd_objects(args):
	ws, index = _index(args)
	key = _map_of(args, ws)
	if not args.live and key in index.game_maps and index.map(key).objects is not None:
		out(index.map(key).objects.search(args.text, args.limit))
		return
	game = args.game or str(ws.path("game") or "") or (index.map(key).record.get("source") if key in index.game_maps else None)
	if not game:
		raise CommandError("Give --game (the game's folder) or import the map first.")
	out(M.find_objects(game, key, args.text, args.limit))


# --- item spawns ----------------------------------------------------------------------------------------

def _spawn_file(ws):
	if ws.spawns is None:
		raise CommandError("The project names no item spawn file: set \"spawns\" in the project file (a .json in the mod's db/CustomLootspawns/CustomSpawnpointsForced, or CustomSpawnpoints for loose loot).")
	if not isinstance(ws.spawns.data, dict):
		raise CommandError(f"{ws.path('spawns')} isn't an item spawn file ({{map name: [spawns]}}).")
	return ws.spawns


def cmd_spawns_list(args):
	ws = _workspace(args)
	spawns, broken = SP.mine(ws)
	if args.references:
		spawns = spawns + SP.others(ws)
	if args.map:
		key = _map_of(args, ws)
		spawns = [s for s in spawns if s.location == key]
	result = {
		"file": str(ws.path("spawns")) if ws.spawns is not None else None, "forced": SP.forced(ws) if ws.spawns is not None else None,
		"spawns": [SP.describe(s, ws) for s in spawns[: args.limit]],
	}
	if broken:
		result["unreadable"] = [{"map": m, "index": i, "message": why} for (m, i), why in broken.items()]
	out(result)


def cmd_spawns_check(args):
	ws = _workspace(args)
	_spawn_file(ws)
	spawns, broken = SP.mine(ws)
	everyone = SP.others(ws) + spawns
	notes, results = [], []
	for (m, i), why in broken.items():
		results.append({"spawn": None, "map": m, "index": i, "errors": [why], "warnings": []})
	for spawn in spawns:
		errors, warnings, spawn_notes = SP.check(ws, spawn, everyone, notes)
		if errors or warnings or spawn_notes or args.all:
			entry = {"spawn": spawn.id, "map": spawn.map_name, "index": spawn.index, "item": SP.facts(ws).name(spawn.item), "errors": errors, "warnings": warnings}
			if spawn_notes:
				entry["notes"] = spawn_notes
			results.append(entry)
	index = ws.zone_index()
	result = {"file": str(ws.path("spawns")), "forced": SP.forced(ws), "maps_imported": index.game_maps, "results": results}
	if notes:
		result["notes"] = notes
	out(result)
	return 1 if args.strict and any(r["errors"] for r in results) else 0


def _spawn_result(ws, doc, spawn_where, label, notes, write):
	"""Check the spawn now at (map name, index) of the file, and say what was (or would be) written."""
	spawns, _broken = SP.mine(ws)
	spawn = next(s for s in spawns if (s.map_name, s.index) == spawn_where)
	everyone = SP.others(ws) + spawns
	errors, warnings, spawn_notes = SP.check(ws, spawn, everyone, notes)
	result = {label: SP.describe(spawn, ws), "record": spawn.record, "errors": errors, "warnings": warnings, "notes": notes + spawn_notes}
	return result, errors


def _save_spawns(ws, result, errors, args):
	if args.write:
		if errors and not args.force:
			raise CommandError("The spawn has errors, so it wasn't written (add --force to write it anyway): " + "; ".join(errors))
		result["written"] = ws.save()
	else:
		result["note"] = "Nothing was written: run it again with --write to save the spawn file."
	out(result)
	return 0


def _spawn_item(ws, text):
	from cli.spec import Resolver

	try:
		return Resolver(ws).item(text)
	except ValueError as e:
		raise CommandError(str(e)) from e


def cmd_spawns_make(args):
	from maps import spawns as S

	ws = _workspace(args)
	doc = _spawn_file(ws)
	key = _map_of(args, ws)
	item = _spawn_item(ws, args.item)
	point = _point(args.at)
	x, z = point[0], point[1]
	y = point[2] if len(point) > 2 else None
	gravity = not args.no_gravity
	try:
		y, notes = SP.place(ws, key, x, z, y, args.exact, gravity)
	except SP.SpawnError as e:
		raise CommandError(str(e)) from e
	always = SP.forced(ws) or args.always
	if args.chance is not None and not 0 < args.chance <= 1:
		raise CommandError("--chance is a probability above 0, up to 1.")
	name = args.name or SP.facts(ws).name(item)
	record = S.spawn_record(item, (x, y, z), args.yaw or 0.0, args.count, always, args.chance if args.chance is not None else 1.0, name, gravity, args.random_rotation)
	if args.alternative_of:
		try:
			record["template"]["Id"] = SP.find(ws, args.alternative_of).id
		except SP.SpawnError as e:
			raise CommandError(str(e)) from e
	placed = []
	doc.change("Add item spawn", lambda data: placed.append(S.add_spawn(data, key, record)))
	result, errors = _spawn_result(ws, doc, placed[0], "spawn", notes, args.write)
	return _save_spawns(ws, result, errors, args)


def cmd_spawns_change(args):
	from maps import spawns as S

	ws = _workspace(args)
	doc = _spawn_file(ws)
	try:
		spawn = SP.find(ws, args.spawn)
	except SP.SpawnError as e:
		raise CommandError(str(e)) from e
	notes, position = [], None
	if args.at:
		point = _point(args.at)
		x, z = point[0], point[1]
		y = point[2] if len(point) > 2 else spawn.position[1]
		gravity = spawn.gravity if args.gravity is None else args.gravity
		try:
			y, notes = SP.place(ws, spawn.location, x, z, y, args.exact, gravity)
		except SP.SpawnError as e:
			raise CommandError(str(e)) from e
		position = (x, y, z)
	if args.chance is not None and not 0 < args.chance <= 1:
		raise CommandError("--chance is a probability above 0, up to 1.")
	item = _spawn_item(ws, args.item) if args.item else None
	record = S.changed_record(
		spawn.record, position=position, yaw=args.yaw, item=item, count=args.count, always=args.always,
		probability=args.chance, gravity=args.gravity, random_rotation=args.random_rotation,
	)
	where = (spawn.map_name, spawn.index)

	def edit(data):
		node = data[where[0]][where[1]]
		node.clear()
		node.update(record)

	doc.change("Change item spawn", edit)
	result, errors = _spawn_result(ws, doc, where, "spawn", notes, args.write)
	return _save_spawns(ws, result, errors, args)


def cmd_spawns_remove(args):
	ws = _workspace(args)
	doc = _spawn_file(ws)
	try:
		spawn = SP.find(ws, args.spawn)
	except SP.SpawnError as e:
		raise CommandError(str(e)) from e

	def edit(data):
		data[spawn.map_name].pop(spawn.index)
		if not data[spawn.map_name] and not args.keep_map:
			data.pop(spawn.map_name)

	doc.change("Remove item spawn", edit)
	result = {"removed": SP.describe(spawn, ws), "written": ws.save() if args.write else []}
	if not args.write:
		result["note"] = "Nothing was written: run it again with --write to save the spawn file."
	out(result)
	return 0


# --- the base game's loot -------------------------------------------------------------------------------

def _loot(ws, location):
	from cli import loot as LT

	try:
		return LT.of(ws, location)
	except LT.LootError as e:
		raise CommandError(str(e)) from e


def _kinds(args):
	from cli import loot as LT

	if not args.kind:
		return None
	kinds = {k.strip() for k in args.kind.split(",")}
	bad = kinds - set(LT.KIND_WORD.values())
	if bad:
		raise CommandError(f"Unknown kind {', '.join(sorted(bad))}: give {', '.join(LT.KIND_WORD.values())}.")
	return kinds


def cmd_loot_map(args):
	from cli import loot as LT

	ws = _workspace(args)
	loot = _loot(ws, _map_of(args, ws))
	result = LT.summary(ws, loot)
	if not loot.has_places:
		result["note"] = "The map was imported before its containers' places were: run `maps import` again for them."
	out(result)


def cmd_loot_item(args):
	from cli import loot as LT

	ws = _workspace(args)
	tpl = _spawn_item(ws, args.item)
	names = SP.facts(ws).name
	kinds = _kinds(args)
	locations = [_map_of(args, ws)] if args.map else ws.zone_index().game_maps
	if not locations:
		raise CommandError("No maps are imported: run `maps import` first.")
	maps, notes = [], []
	for location in locations:
		try:
			loot = LT.of(ws, location)
		except LT.LootError as e:
			if args.map:
				raise CommandError(str(e)) from e
			notes.append(str(e))
			continue
		if loot.has(tpl):
			found = LT.item_on(ws, names, loot, tpl, args.limit, kinds)
			if found["spots"]:
				found["multipliers"] = LT.multipliers(loot)
				maps.append(found)
	maps.sort(key=lambda m: -m["per_raid"])
	result = {"item": names(tpl), "tpl": tpl, "maps": maps}
	if not maps:
		result["note"] = f"{names(tpl)} isn't loot on {'that map' if args.map else 'any map whose loot was read'} (outside the seasonal events)."
	if notes:
		result["notes"] = notes
	out(result)


def cmd_loot_spot(args):
	from cli import loot as LT

	ws = _workspace(args)
	loot = _loot(ws, _map_of(args, ws))
	names = SP.facts(ws).name
	if args.id:
		spot = LT.by_id(loot, args.id)
		if spot is None:
			raise CommandError(f"No loot spot or container on {loot.location} has the id '{args.id}'.")
		out({"spots": [LT.what_it_holds(ws, names, loot, spot, args.limit)], "multipliers": LT.multipliers(loot)})
		return
	if not args.at:
		raise CommandError("Give --at x,z (or x,z,y) or --id <locationId or container id>.")
	point = _point(args.at)
	near = LT.nearest(loot, point[0], point[1], point[2] if len(point) > 2 else None, args.radius, _kinds(args))
	if not near:
		raise CommandError(f"No loot spot within {args.radius:g} m of {args.at} on {loot.location}: try a bigger --radius.")
	spots = []
	for spot, gap in near[: args.spots]:
		row = LT.what_it_holds(ws, names, loot, spot, args.limit)
		row["distance"] = round(gap, 2)
		spots.append(row)
	out({"spots": spots, "more": max(len(near) - args.spots, 0), "multipliers": LT.multipliers(loot)})


# --- trader offers --------------------------------------------------------------------------------------

def _offers(args):
	from cli import offers as OF

	ws = _workspace(args)
	try:
		OF.assort_of(ws)
	except OF.OfferError as e:
		raise CommandError(str(e)) from e
	return ws, OF, SP.facts(ws).name


def _offer_spec(args, new):
	"""The keys of an offer (as an AssortmentUnlock's spec has them) from the options given."""
	spec = {}
	if new:
		if bool(args.item) == bool(args.composite):
			raise CommandError("Give the item to sell: --item <name or id>, or --composite <a composite item's name>.")
		spec["item" if args.item else "composite"] = args.item or args.composite
	if args.barter:
		entries = []
		for text in args.barter:
			name, _eq, count = text.rpartition("=")
			try:
				entries.append({"item": name if name else text, "count": int(count) if name else 1})
			except ValueError as e:
				raise CommandError(f"--barter takes <item>=<count>, not '{text}'") from e
		spec["barter"] = entries
	elif args.price is not None:
		spec["price"] = args.price
		spec["currency"] = args.currency or "roubles"
	elif new:
		raise CommandError("Give the price: --price <n> (--currency roubles, dollars or euros), or --barter <item>=<count> (repeatable).")
	for key, value in (("loyaltyLevel", args.level), ("stack", args.stack), ("buyLimit", args.buy_limit)):
		if value is not None:
			spec[key] = value
	return spec


def _offer_problems(ws, offer_ids=()):
	found = [p for p in _issues(ws) if p["file"] in ("assort", "questassort")]
	return [p for p in found if not offer_ids or any(o in p["path"] for o in offer_ids)] if offer_ids else found


def _offer_result(ws, result, args):
	result["written"] = ws.save() if args.write else []
	if not args.write:
		result["note"] = "Nothing was written: run it again with --write to save."
	out(result)
	return 0


def cmd_offers_list(args):
	ws, OF, names = _offers(args)
	assort = ws.assort.data
	offers = [OF.describe(ws, o, names) for o in A.offer_ids(assort)]
	if args.item:
		text = args.item.lower()
		offers = [o for o in offers if text in o["item"].lower() or text == o["tpl"]]
	out({"file": str(ws.path("assort")), "trader": ws.trader_id or None, "offers": offers[: args.limit], "count": len(offers)})


def cmd_offers_add(args):
	from cli.spec import Resolver, SpecError, _Problems, build_offer

	ws, OF, names = _offers(args)
	spec = _offer_spec(args, new=True)
	if args.level is not None and args.level not in A.LEVELS:
		raise CommandError("--level is a trader loyalty level: 1 to 4.")
	problems = _Problems()
	built = build_offer(spec, Resolver(ws), "offer", problems)
	try:
		problems.raise_any()
	except SpecError as e:
		out({"error": "The offer has problems; nothing was changed.", "problems": e.problems})
		return 1
	if built is None:
		raise CommandError("The offer's item couldn't be made.")
	items, barter, level = built
	if args.id:
		if args.id in A.offer_ids(ws.assort.data):
			raise CommandError(f"The assort has an offer {args.id} already.")
		old = items[0]["_id"]
		for part in items:
			part["_id"] = args.id if part["_id"] == old else part["_id"]
			if part.get("parentId") == old:
				part["parentId"] = args.id
	added = []
	ws.assort.change("Add offer", lambda data: added.append(A.add_offer(data, items, barter, level)))
	offer = added[0]
	return _offer_result(ws, {"offer": OF.describe(ws, offer, names), "problems": _offer_problems(ws, [offer])}, args)


def cmd_offers_change(args):
	from cli.spec import Resolver, SpecError, _Problems, _barter

	ws, OF, names = _offers(args)
	try:
		offer = OF.find(ws, args.offer, names)
	except OF.OfferError as e:
		raise CommandError(str(e)) from e
	spec = _offer_spec(args, new=False)
	if args.level is not None and args.level not in A.LEVELS:
		raise CommandError("--level is a trader loyalty level: 1 to 4.")
	barter = None
	if "barter" in spec or "price" in spec:
		problems = _Problems()
		barter = _barter(spec, Resolver(ws), "offer", problems)
		try:
			problems.raise_any()
		except SpecError as e:
			out({"error": "The price has problems; nothing was changed.", "problems": e.problems})
			return 1
	before = OF.describe(ws, offer, names)
	ws.assort.change("Change offer", lambda data: OF.change(data, offer, barter, args.level, args.stack, args.buy_limit, args.unlimited))
	result = {"before": before, "offer": OF.describe(ws, offer, names), "problems": _offer_problems(ws, [offer])}
	return _offer_result(ws, result, args)


def cmd_offers_remove(args):
	ws, OF, names = _offers(args)
	try:
		offer = OF.find(ws, args.offer, names)
	except OF.OfferError as e:
		raise CommandError(str(e)) from e
	removed = OF.describe(ws, offer, names)
	rewards = OF.unlocked_by(ws, offer)
	ws.assort.change("Remove offer", lambda data: A.remove_offer(data, offer))
	locks = removed.get("locks", [])
	if locks and ws.questassort is not None:
		ws.questassort.change("Remove locks", lambda data: [data[l["section"]].pop(offer, None) for l in locks])
	result = {"removed": removed, "locks_removed": locks}
	if rewards:
		result["note_rewards"] = [f"{OF.quest_name(ws, q)} still has an AssortmentUnlock reward ({r}) for this item: change or remove it (`quest show`, `quest update`)." for q, r in rewards]
	result["problems"] = _offer_problems(ws)
	return _offer_result(ws, result, args)


# --- composite items ------------------------------------------------------------------------------------

def _composite_entry(ws, text):
	"""The id of a saved composite item, by id or name (exactly, any case)."""
	entries = ws.library.entries
	if text in entries:
		return text
	named = [i for i, e in entries.items() if str(e.get("name", "")).lower() == text.lower()]
	if len(named) == 1:
		return named[0]
	if named:
		raise CommandError(f"{len(named)} saved composite items are called '{text}': {', '.join(named)}. Use the id.")
	raise CommandError(f"No saved composite item '{text}' (`composites list` lists them; vanilla ones can't be changed, only copied with `composites make --from`).")


def _composite_row(ws, entry_id, parts_too=False):
	from core import parts as PT

	entry = ws.library.entries[entry_id]
	parts = entry.get("items") or []
	names = SP.facts(ws).name
	main = next(iter(PT.roots([p for p in parts if isinstance(p, dict)])), None) if parts else None
	row = {"id": entry_id, "name": entry.get("name", ""), "parts": len(parts), "main": names(main.get("_tpl", "")) if main else ""}
	issues = A.validate_composite(entry)
	if issues:
		row["problems"] = [{"level": i.level, "path": list(i.path), "message": i.message} for i in issues]
	if parts_too:
		row["items"] = [dict(p, name=names(p.get("_tpl", ""))) if isinstance(p, dict) else p for p in parts]
	return row


def cmd_composites_list(args):
	ws = _workspace(args)
	rows = [_composite_row(ws, i) for i, _name in ws.library.names()]
	if args.text:
		rows = [r for r in rows if args.text.lower() in r["name"].lower() or args.text.lower() in r["main"].lower()]
	out({"file": str(ws.library.path), "composites": rows})


def cmd_composites_show(args):
	ws = _workspace(args)
	out(_composite_row(ws, _composite_entry(ws, args.composite), parts_too=True))


def cmd_composites_make(args):
	from cli.spec import Resolver
	from core.ids import new_id

	ws = _workspace(args)
	resolver = Resolver(ws)
	given = [bool(args.source), bool(args.parts), bool(args.item)]
	if sum(given) != 1:
		raise CommandError("Give what it is made of: --from <a vanilla or saved composite item>, --parts <a JSON file of parts>, or --item <the main item> (with --mod).")
	if args.mod and not args.item:
		raise CommandError("--mod attaches parts to --item's main part.")
	try:
		if args.source:
			parts = resolver.composite(args.source)
		elif args.parts:
			data = _read_spec(args.parts)
			parts = data.get("items") if isinstance(data, dict) else data
			if not isinstance(parts, list) or not all(isinstance(p, dict) for p in parts):
				raise CommandError("--parts is a JSON list of item parts ({_id, _tpl, parentId, slotId, upd}), or a saved entry {name, items}.")
			from schema.copying import with_new_ids

			parts = with_new_ids(parts)
		else:
			main = {"_id": new_id(), "_tpl": resolver.item(args.item)}
			parts = [main]
			for text in args.mod or []:
				slot, eq, item = text.partition("=")
				if not eq or not slot or not item:
					raise CommandError(f"--mod takes <slot>=<item> (mod_magazine=<name or id>), not '{text}'")
				parts.append({"_id": new_id(), "_tpl": resolver.item(item), "parentId": main["_id"], "slotId": slot})
	except ValueError as e:
		raise CommandError(str(e)) from e
	if any(e.get("name", "").lower() == args.name.lower() for e in ws.library.entries.values()) and not args.force:
		raise CommandError(f"A saved composite item is called '{args.name}' already: give another --name (or --force).")
	entry_id = new_id()
	ws.library.entries[entry_id] = A.new_composite(args.name, parts)
	row = _composite_row(ws, entry_id, parts_too=True)
	errors = [p for p in row.get("problems", []) if p["level"] == ERROR]
	if args.write:
		if errors and not args.force:
			raise CommandError("The composite item has errors, so it wasn't saved (add --force to save it anyway): " + "; ".join(p["message"] for p in errors))
		ws.library.save()
		row["written"] = str(ws.library.path)
	else:
		row["note"] = "Nothing was written: run it again with --write to save it with the app's composite items."
	out(row)
	return 0


def cmd_composites_remove(args):
	ws = _workspace(args)
	entry_id = _composite_entry(ws, args.composite)
	row = _composite_row(ws, entry_id)
	ws.library.entries.pop(entry_id)
	result = {"removed": row}
	if args.write:
		ws.library.save()
		result["written"] = str(ws.library.path)
	else:
		result["note"] = "Nothing was written: run it again with --write to remove it from the app's composite items."
	out(result)
	return 0


# --- the parser -----------------------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
	"""argparse, taking coordinates that start with a minus (--at -60,-20) as values rather than as unknown options."""

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._negative_number_matcher = re.compile(r"^-\d+$|^-\d*\.\d+$|^-?\d*\.?\d+(,-?\d*\.?\d+)+$")


def parser():
	p = _Parser(prog="python -m cli", description="Make and check SPT quests, quest zones, item spawns, trader offers and composite items; read the maps and the base game's loot. Prints JSON.")
	p.add_argument("--project", help=f"the project file (JSON) naming the files to work on; default: ${PROJECT_ENV}")
	p.add_argument("--maps", help="the folder of imported maps (default: the SPT version's in data/maps)")
	p.add_argument("--game-version", help=f"the SPT version to work for ({', '.join(versions.KEYS)}; default: the project's, else the app's setting)")
	sub = p.add_subparsers(dest="command", required=True)

	c = sub.add_parser("find", help="search items, traders, quests, maps, categories, composite items by name or id")
	c.add_argument("text")
	c.add_argument("--kind", help="comma-separated: item, category, trader, quest, map, achievement, customization, composite, my_composite")
	c.add_argument("--limit", type=int, default=20)
	c.set_defaults(run=cmd_find)

	c = sub.add_parser("kinds", help="the condition / reward kinds and spec shorthands, or the fields of one kind")
	c.add_argument("group", nargs="?", help="task, subtask, reward, quest or shorthand")
	c.add_argument("kind", nargs="?")
	c.set_defaults(run=cmd_kinds)

	c = sub.add_parser("usage", help="how the base game's quests fill in a kind's fields, with quests that use each value")
	c.add_argument("group", help="task, subtask, reward or quest")
	c.add_argument("kind", nargs="?", help="the condition or reward kind (none for quest)")
	c.add_argument("field", nargs="?", help="a field, or dotted path (counter.conditions.0.target); none for a summary of every field")
	c.add_argument("--where", action="append", help="only items with path=value (value as JSON: 5, true, \"Survived\"), or with path at all; repeatable")
	c.add_argument("--limit", type=int, default=15)
	c.set_defaults(run=cmd_usage)

	q = sub.add_parser("quest", help="list, show, add, update or remove quests").add_subparsers(dest="action", required=True)
	c = q.add_parser("list")
	c.set_defaults(run=cmd_quest_list)
	c = q.add_parser("show", help="a quest as a spec (or --raw JSON); also base-game and reference quests, to read")
	c.add_argument("quest", help="its id or name")
	c.add_argument("--raw", action="store_true")
	c.add_argument("--out", help="write it to this file (UTF-8) instead of printing it")
	c.set_defaults(run=cmd_quest_show)
	for name, run, text in (("add", cmd_quest_add, "add quests from a spec file (- reads stdin)"), ("update", cmd_quest_update, "replace quests (by the spec's id) from a spec file")):
		c = q.add_parser(name, help=text)
		c.add_argument("spec")
		c.add_argument("--write", action="store_true", help="save the files (otherwise nothing is written)")
		c.add_argument("--show", action="store_true", help="also print the quest JSON that would be written")
		c.set_defaults(run=run)
	c = q.add_parser("convert", help="make the quests fit the project's SPT version: keys its server needs or renamed, text they carry")
	c.add_argument("--write", action="store_true")
	c.set_defaults(run=cmd_quest_convert)
	c = q.add_parser("remove")
	c.add_argument("quest")
	c.add_argument("--text", action="store_true", help="also remove its text from the locale")
	c.add_argument("--write", action="store_true")
	c.set_defaults(run=cmd_quest_remove)

	c = sub.add_parser("check", help="every problem in the project's files (quests, text, assort, locks, zones, item spawns)")
	c.add_argument("--limit", type=int, default=0)
	c.add_argument("--strict", action="store_true", help="exit with 1 when there are errors")
	c.add_argument("--server", action="store_true", help="also load the saved quests and text with the SPT server's own code (needs dotnet)")
	c.add_argument("--spt", help="for --server: the SPT install's SPT_Runtime folder, or the folder holding it")
	c.set_defaults(run=cmd_check)

	pr = sub.add_parser("project", help="write project files for a mod that has quests, or show what a project uses").add_subparsers(dest="action", required=True)
	c = pr.add_parser("init", help="a project file per trader of a WTT-CommonLib mod (db/CustomQuests/<trader>/...)")
	c.add_argument("--mod", required=True, help="the mod's folder (the one with db/)")
	c.add_argument("--out", required=True, help="the folder to write the project files in")
	c.add_argument("--language", default="en", help="the text file to work on (Locales/<language>.json)")
	c.add_argument("--game", help="the game's folder, for maps, game data and the server check")
	c.add_argument("--trader", help="also start a project for this trader id, which has no quests in the mod yet")
	c.add_argument("--write", action="store_true")
	c.add_argument("--replace", action="store_true", help="write over project files that are already there")
	c.set_defaults(run=cmd_project_init)
	c = pr.add_parser("show", help="the project's files, and where game data, names, references and maps come from")
	c.set_defaults(run=cmd_project_show)

	c = sub.add_parser("package", help="write the project's quests, text, locks, zones, item spawns and new offers as a mod's db folder for WTT-CommonLib")
	c.add_argument("--out", required=True, help="the mod's folder (db/CustomQuests and db/CustomQuestZones go in it)")
	c.add_argument("--write", action="store_true")
	c.add_argument("--force", action="store_true", help="write it even when the project has errors")
	c.set_defaults(run=cmd_package)

	m = sub.add_parser("maps", help="import the game's maps, or list them").add_subparsers(dest="action", required=True)
	c = m.add_parser("import", help="read the game's maps (zones, floors, areas) into data/maps")
	c.add_argument("game", nargs="?", help="the game's folder (default: \"game\" in the project file)")
	c.add_argument("--only", help="comma-separated maps")
	c.add_argument("--verbose", action="store_true")
	c.set_defaults(run=cmd_maps_import)
	c = m.add_parser("list")
	c.set_defaults(run=cmd_maps_list)
	c = m.add_parser("verify", help="check the imported maps against the game's own quests and achievements")
	c.add_argument("database", nargs="?", help="an SPT_Data/database folder (default: the one in Settings, else the bundled copy)")
	c.add_argument("--strict", action="store_true", help="exit with 1 when there are errors")
	c.set_defaults(run=cmd_maps_verify)

	z = sub.add_parser("zones", help="list, look up, make, check and draw quest zones").add_subparsers(dest="action", required=True)
	c = z.add_parser("list")
	c.add_argument("--map")
	c.add_argument("--kind", choices=M.ZONE_KINDS)
	c.add_argument("--source", choices=("game", "custom"))
	c.add_argument("--id", help="part of the id")
	c.add_argument("--near", help="x,z")
	c.add_argument("--radius", type=float, default=50.0)
	c.add_argument("--limit", type=int, default=200)
	c.set_defaults(run=cmd_zones_list)
	c = z.add_parser("at", help="the floors, areas and zones at a spot")
	c.add_argument("--map", required=True)
	c.add_argument("point", help="x,z")
	c.add_argument("--y", type=float, help="the height to look at (default: the lowest floor)")
	c.add_argument("--radius", type=float, default=20.0)
	c.add_argument("--limit", type=int, default=15)
	c.set_defaults(run=cmd_zones_at)
	c = z.add_parser("find", help="places by the name players use (White Knight, dorms, gas station): named places, areas, objects")
	c.add_argument("text")
	c.add_argument("--map", help="only this map (default: every imported map)")
	c.add_argument("--limit", type=int, default=10)
	c.set_defaults(run=cmd_zones_find)
	c = z.add_parser("building", help="the building at a spot: outline, angle, storeys, rooms, and a zone covering it")
	c.add_argument("--map", required=True)
	c.add_argument("--at", help="x,z of a spot in or near the building")
	c.add_argument("--place", help="instead of --at: a place's name (as `zones find` takes it)")
	c.add_argument("--radius", type=float, default=40.0, help="how far around the spot to look (metres)")
	c.add_argument("--margin", type=float, default=1.0, help="metres the suggested zone reaches past the outline")
	c.add_argument("--picture", help="also draw it to this PNG (the suggested zone in green)")
	c.add_argument("--floor", type=float, help="for --picture: only the floor near this height")
	c.set_defaults(run=cmd_zones_building)
	c = z.add_parser("make", help="a new custom zone standing on the floor, checked")
	c.add_argument("--map", required=True)
	c.add_argument("--id", required=True)
	c.add_argument("--kind", required=True, choices=tuple(Z.CUSTOM_TYPE))
	c.add_argument("--at", required=True, help="x,z or x,z,y (y picks the floor nearest that height)")
	c.add_argument("--y", type=float)
	c.add_argument("--size", help="width,height,depth in metres (default 4,3,4)")
	c.add_argument("--yaw", type=float, help="turn in degrees, clockwise from north (default 0)")
	c.add_argument("--building", action="store_true", help="cover the whole building at --at: its outline, angle and every storey (see `zones building`)")
	c.add_argument("--margin", type=float, default=1.0, help="for --building: metres past the outline")
	c.add_argument("--slope", action="store_true", help="on stairs or a ramp: reach down to the lowest floor of the walk under it")
	c.add_argument("--name", help="ZoneName (default: the id)")
	c.add_argument("--picture", help="also draw it to this PNG")
	c.add_argument("--radius", type=float, default=25.0, help="for --picture")
	c.add_argument("--one-floor", action="store_true", help="for --picture: only the floor near the zone")
	c.add_argument("--write", action="store_true")
	c.add_argument("--file", help="the zone file to add it to (default: \"zones\" in the project file)")
	c.add_argument("--replace", action="store_true", help="replace a zone with the same id on the same map")
	c.add_argument("--force", action="store_true", help="write it even with errors")
	c.set_defaults(run=cmd_zones_make)
	c = z.add_parser("check", help="check custom zone files")
	c.add_argument("files", nargs="*")
	c.add_argument("--all", action="store_true", help="list zones without problems too")
	c.add_argument("--rooms", action="store_true", help="also list the rooms (named objects) and floors inside each zone")
	c.set_defaults(run=cmd_zones_check)
	c = z.add_parser("edit", help="open a window with the maps in 3D to place and change zones with the mouse")
	c.add_argument("--file", help="the zone file to edit (default: \"zones\" in the project file; made when first saved)")
	c.add_argument("--spawns", help="the item spawn file to edit (default: \"spawns\" in the project file; made when first saved)")
	c.add_argument("--map", help="the map to show first")
	c.set_defaults(run=cmd_zones_edit)
	c = z.add_parser("render", help="draw part of a map to a PNG")
	c.add_argument("--map", required=True)
	c.add_argument("--out", required=True)
	c.add_argument("--at", help="x,z of the middle (default: the middle of the map)")
	c.add_argument("--zone", help="centre on this zone")
	c.add_argument("--radius", type=float, default=40.0)
	c.add_argument("--size", type=int, default=900)
	c.add_argument("--floor", type=float, help="only show the floor within 2.5 m of this height")
	c.add_argument("--highlight", help="comma-separated zone ids to draw thicker")
	c.add_argument("--no-labels", action="store_true")
	c.set_defaults(run=cmd_zones_render)
	c = z.add_parser("areas", help="the map's areas (its places: dorms, gas station, ...)")
	c.add_argument("--map", required=True)
	c.add_argument("text", nargs="?")
	c.set_defaults(run=cmd_areas)
	c = z.add_parser("objects", help="find objects by name (in the imported map's object index; --live reads the game's files)")
	c.add_argument("--map", required=True)
	c.add_argument("text")
	c.add_argument("--game")
	c.add_argument("--live", action="store_true", help="read the game's files instead of the index (slow)")
	c.add_argument("--limit", type=int, default=50)
	c.set_defaults(run=cmd_objects)

	sp = sub.add_parser("spawns", help="list, check, make, change and remove the project's item spawns (WTT CustomLootspawns)").add_subparsers(dest="action", required=True)
	c = sp.add_parser("list", help="the spawns of the project's item spawn file")
	c.add_argument("--map")
	c.add_argument("--references", action="store_true", help="also the reference files' spawns")
	c.add_argument("--limit", type=int, default=500)
	c.set_defaults(run=cmd_spawns_list)
	c = sp.add_parser("check", help="check every spawn of the project's item spawn file (as the Zones tab does)")
	c.add_argument("--all", action="store_true", help="list spawns without problems too (with their notes: how often a loose one comes)")
	c.add_argument("--strict", action="store_true", help="exit with 1 when there are errors")
	c.set_defaults(run=cmd_spawns_check)
	c = sp.add_parser("make", help="a new item spawn on the floor at a spot, checked")
	c.add_argument("--map", required=True)
	c.add_argument("--item", required=True, help="the item's name or id (a custom item's id works)")
	c.add_argument("--at", required=True, help="x,z or x,z,y (y picks the floor nearest that height)")
	c.add_argument("--exact", action="store_true", help="put it at the height given (x,z,y), not on the floor")
	c.add_argument("--count", type=int, default=1, help="the stack's count (money and ammo get a random one)")
	c.add_argument("--yaw", type=float, help="turn in degrees about the up axis")
	c.add_argument("--chance", type=float, help="the probability: for loose loot, its weight in the draw; for alternatives, their weight")
	c.add_argument("--always", action="store_true", help="in a loose loot file: spawn every raid (IsAlwaysSpawn; a forced file's always do)")
	c.add_argument("--alternative-of", help="share the template Id of this spawn (Id or <map>:<index>): one of them spawns a raid")
	c.add_argument("--name", help="the start of its template Id (default: the item's name)")
	c.add_argument("--no-gravity", action="store_true", help="stay where placed instead of falling (it is then put on the floor, not above it)")
	c.add_argument("--random-rotation", action="store_true")
	c.add_argument("--write", action="store_true")
	c.add_argument("--force", action="store_true", help="write it even with errors")
	c.set_defaults(run=cmd_spawns_make)
	c = sp.add_parser("change", help="change a spawn of the project's item spawn file; the rest of it is kept")
	c.add_argument("spawn", help="its template Id (or a unique part of it), or <map>:<index> from `spawns list`")
	c.add_argument("--at", help="move it: x,z or x,z,y (y picks the floor nearest it; default: nearest its height now)")
	c.add_argument("--exact", action="store_true", help="with --at x,z,y: at that height, not on the floor")
	c.add_argument("--item", help="another item (its parts are dropped)")
	c.add_argument("--count", type=int)
	c.add_argument("--yaw", type=float)
	c.add_argument("--chance", type=float)
	c.add_argument("--always", action=argparse.BooleanOptionalAction, default=None)
	c.add_argument("--gravity", action=argparse.BooleanOptionalAction, default=None)
	c.add_argument("--random-rotation", action=argparse.BooleanOptionalAction, default=None)
	c.add_argument("--write", action="store_true")
	c.add_argument("--force", action="store_true", help="write it even with errors")
	c.set_defaults(run=cmd_spawns_change)
	c = sp.add_parser("remove", help="remove a spawn from the project's item spawn file")
	c.add_argument("spawn", help="its template Id (or a unique part of it), or <map>:<index>")
	c.add_argument("--keep-map", action="store_true", help="keep the map's name in the file when its last spawn goes")
	c.add_argument("--write", action="store_true")
	c.set_defaults(run=cmd_spawns_remove)

	lt = sub.add_parser("loot", help="the base game's loot (read only): a map's, where an item spawns, what a spot holds").add_subparsers(dest="action", required=True)
	c = lt.add_parser("map", help="a map's loot: spots, containers, loose loot a raid, the multipliers used")
	c.add_argument("--map", required=True)
	c.set_defaults(run=cmd_loot_map)
	c = lt.add_parser("item", help="where an item spawns, with its chance in a raid at each spot (every imported map, or --map)")
	c.add_argument("item", help="its name or id")
	c.add_argument("--map")
	c.add_argument("--kind", help="comma-separated: loose, container, quest_item")
	c.add_argument("--limit", type=int, default=15, help="the most spots per map")
	c.set_defaults(run=cmd_loot_item)
	c = lt.add_parser("spot", help="what a loot spot or container can hold, with each item's chance")
	c.add_argument("--map", required=True)
	c.add_argument("--at", help="x,z or x,z,y: the spots nearest it")
	c.add_argument("--id", help="instead of --at: a spot's locationId or a container's id")
	c.add_argument("--radius", type=float, default=3.0, help="for --at: metres to look around")
	c.add_argument("--kind", help="for --at, comma-separated: loose, container, quest_item")
	c.add_argument("--spots", type=int, default=3, help="for --at: the most spots")
	c.add_argument("--limit", type=int, default=30, help="the most items per spot")
	c.set_defaults(run=cmd_loot_spot)

	of = sub.add_parser("offers", help="list, add, change and remove the offers in the project's trader assort").add_subparsers(dest="action", required=True)
	c = of.add_parser("list", help="the assort's offers: item, price, level, stack, buy limit, quest locks")
	c.add_argument("--item", help="only offers whose item's name has this in it (or this item id)")
	c.add_argument("--limit", type=int, default=500)
	c.set_defaults(run=cmd_offers_list)

	def price_options(c):
		c.add_argument("--price", type=int, help="the price in money")
		c.add_argument("--currency", choices=("roubles", "dollars", "euros"), help="for --price (default roubles)")
		c.add_argument("--barter", action="append", help="instead of --price: an item and count asked for, <item>=<count> (repeatable)")
		c.add_argument("--level", type=int, help="the trader loyalty level that sells it (1 to 4)")
		c.add_argument("--stack", type=int, help="how many the trader has (StackObjectsCount)")
		c.add_argument("--buy-limit", type=int, help="the most a player may buy per restock (0 for none)")
		c.add_argument("--write", action="store_true")

	c = of.add_parser("add", help="a new offer: an item or composite item, its price, level, stack, buy limit")
	c.add_argument("--item", help="the item's name or id")
	c.add_argument("--composite", help="instead of --item: a saved or vanilla composite item's name")
	c.add_argument("--id", help="the offer's id (default: a new one)")
	price_options(c)
	c.set_defaults(run=cmd_offers_add)
	c = of.add_parser("change", help="change an offer's price, level, stack or buy limit; the rest is kept")
	c.add_argument("offer", help="the offer's id, or the item only one offer sells")
	c.add_argument("--unlimited", action=argparse.BooleanOptionalAction, default=None, help="UnlimitedCount")
	price_options(c)
	c.set_defaults(run=cmd_offers_change)
	c = of.add_parser("remove", help="remove an offer, and its quest locks")
	c.add_argument("offer", help="the offer's id, or the item only one offer sells")
	c.add_argument("--write", action="store_true")
	c.set_defaults(run=cmd_offers_remove)

	co = sub.add_parser("composites", help="list, show, make and remove the app's saved composite items (its Composite items tab)").add_subparsers(dest="action", required=True)
	c = co.add_parser("list", help="the saved composite items: name, main item, parts, problems")
	c.add_argument("text", nargs="?", help="only those whose name or main item has this in it")
	c.set_defaults(run=cmd_composites_list)
	c = co.add_parser("show", help="a saved composite item with its parts")
	c.add_argument("composite", help="its id or name")
	c.set_defaults(run=cmd_composites_show)
	c = co.add_parser("make", help="save a new composite item: a copy of another, parts from a file, or an item with mods")
	c.add_argument("--name", required=True)
	c.add_argument("--from", dest="source", help="copy a vanilla composite item (preset) or a saved one, by name or id")
	c.add_argument("--parts", help="a JSON file of parts (- reads stdin): [{_id, _tpl, parentId, slotId, upd}], or {name, items}")
	c.add_argument("--item", help="the main item's name or id")
	c.add_argument("--mod", action="append", help="with --item: a part in a slot of the main item, <slot>=<item> (repeatable)")
	c.add_argument("--write", action="store_true")
	c.add_argument("--force", action="store_true", help="save it even with errors, or a name taken already")
	c.set_defaults(run=cmd_composites_make)
	c = co.add_parser("remove", help="remove a saved composite item")
	c.add_argument("composite", help="its id or name")
	c.add_argument("--write", action="store_true")
	c.set_defaults(run=cmd_composites_remove)
	return p


def _finish(result):
	out(result)
	return 0


def main(argv=None):
	if hasattr(sys.stdout, "reconfigure"):
		sys.stdout.reconfigure(encoding="utf-8")
	args = parser().parse_args(argv)
	try:
		code = args.run(args)
	except CommandError as e:
		out({"error": str(e)})
		return 1
	return code or 0
