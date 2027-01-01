"""The project's trader offers on their own (`python -m cli offers ...`): the assort file's offers listed, made, changed
and removed with schema.assort, as an AssortmentUnlock reward's spec makes them (cli/spec.build_offer), and what
`package` writes of them. No Qt.

How the server gets them (WTT-ServerCommonLib, checked in its source): a mod's own trader loads its assort with its
trader (the assort file beside its base.json, which the project edits in place). New offers for a base-game trader go
in db/CustomAssortSchemes/*.json, {trader key or id: {items, barter_scheme, loyal_level_items}}, which
WTTCustomAssortSchemeService.CreateCustomAssortSchemes merges into that trader's assort (items added, prices and levels
set by offer id). So `package` writes only offers for a base-game trader that its own assort doesn't have already.
"""

from core.questtext import quest_label
from schema import assort as A

MAX_STACK = 9999999


class OfferError(Exception):
	pass


def assort_of(ws):
	if ws.assort is None:
		raise OfferError("The project names no trader assort: set \"assort\" in the project file (the trader's assort.json, or a new file for a base-game trader's new offers).")
	data = ws.assort.data
	if not isinstance(data, dict) or not all(isinstance(data.get(k), (list if k == "items" else dict)) for k in ("items", "barter_scheme", "loyal_level_items")):
		raise OfferError(f"{ws.path('assort')} isn't a trader assort ({{items, barter_scheme, loyal_level_items}}).")
	return data


def quest_name(ws, quest_id):
	quest = ws.quests.data.get(quest_id)
	if isinstance(quest, dict):
		return quest_label(quest, quest_id)
	return ws.gamedata.quest_name(quest_id) or quest_id


def locks_of(ws, offer_id):
	"""[{section, quest, name}] of the quest locks on an offer."""
	if ws.questassort is None:
		return []
	found = []
	for section in A.QUEST_LOCKS:
		quest_id = (ws.questassort.data.get(section) or {}).get(offer_id)
		if quest_id:
			found.append({"section": section, "quest": quest_id, "name": quest_name(ws, quest_id)})
	return found


def describe(ws, offer_id, names):
	"""An offer as the commands list it."""
	assort = ws.assort.data
	parts = A.offer_parts(assort, offer_id)
	root = parts[0] if parts else {}
	upd = root.get("upd") or {}
	entry = {
		"id": offer_id, "item": names(root.get("_tpl", "")), "tpl": root.get("_tpl", ""), "parts": len(parts),
		"loyaltyLevel": assort["loyal_level_items"].get(offer_id),
		"price": [
			[{"item": names(b.get("_tpl", "")), "tpl": b.get("_tpl", ""), "count": b.get("count")} for b in option if isinstance(b, dict)]
			for option in assort["barter_scheme"].get(offer_id) or [] if isinstance(option, list)
		],
		"stack": upd.get("StackObjectsCount"), "unlimited": upd.get("UnlimitedCount") is True,
	}
	if upd.get("BuyRestrictionMax"):
		entry["buyLimit"] = upd["BuyRestrictionMax"]
	locks = locks_of(ws, offer_id)
	if locks:
		entry["locks"] = locks
	return entry


def find(ws, text, names):
	"""The id of the offer named by text: its id, or the name or id of the item only one offer sells."""
	assort = assort_of(ws)
	offers = A.offer_ids(assort)
	if text in offers:
		return text
	selling = [o for o in offers if A.offer_tpl(assort, o) == text or names(A.offer_tpl(assort, o)).lower() == text.lower()]
	if len(selling) == 1:
		return selling[0]
	if selling:
		raise OfferError(f"{len(selling)} offers sell '{text}': {', '.join(selling)}. Give the offer's id.")
	raise OfferError(f"The assort has no offer '{text}' (give an offer id from `offers list`, or the item one offer sells).")


def change(assort, offer_id, barter=None, level=None, stack=None, buy_limit=None, unlimited=None):
	"""Change an offer's price (a barter scheme), level, stack, buy limit or UnlimitedCount; the rest is kept."""
	if barter is not None:
		assort["barter_scheme"][offer_id] = barter
	if level is not None:
		assort["loyal_level_items"][offer_id] = level
	root = next(p for p in assort["items"] if p.get("_id") == offer_id)
	if any(v is not None for v in (stack, buy_limit, unlimited)):
		upd = dict(root.get("upd") or {})
		if stack is not None:
			upd["StackObjectsCount"] = stack
		if unlimited is not None:
			upd["UnlimitedCount"] = unlimited
		if buy_limit is not None:
			if buy_limit:
				upd.update(BuyRestrictionMax=buy_limit, BuyRestrictionCurrent=upd.get("BuyRestrictionCurrent", 0))
			else:
				upd.pop("BuyRestrictionMax", None)
				upd.pop("BuyRestrictionCurrent", None)
		root["upd"] = upd


def unlocked_by(ws, offer_id):
	"""[(quest id, reward id)] of the quests' AssortmentUnlock rewards locked to this offer (which name its item)."""
	assort = ws.assort.data
	tpl = A.offer_tpl(assort, offer_id)
	locks = {(l["section"], l["quest"]) for l in locks_of(ws, offer_id)}
	return [(q, reward.get("id", "")) for q, status, reward, found in A.unlocks(ws.quests.data, ws.trader_id or None) if found == tpl and (status, q) in locks]


def base_game_assort(ws, trader_id):
	"""The game's own assort of a base-game trader (from the SPT database the workspace reads), or None."""
	relative = f"traders/{trader_id}/assort.json"
	data = ws.gamedata.read(relative) if ws.gamedata.path(relative) is not None else None
	return data if isinstance(data, dict) else None


def package(ws):
	"""({trader id: assort of the offers to write in db/CustomAssortSchemes}, notes) for `package`."""
	notes = []
	if ws.assort is None or not A.offer_ids(ws.assort.data or {}):
		return {}, notes
	trader = ws.trader_id
	assort = ws.assort.data
	if not trader:
		return {}, ["The project's assort isn't packaged: the project names no trader (\"trader\")."]
	if trader not in ws.gamedata.traders:
		return {}, [f"The project's assort is the mod's own trader's ({ws.gamedata.trader_name(trader) or trader}), loaded with the trader by the mod: it isn't packaged again."]
	own = base_game_assort(ws, trader)
	known = set(A.offer_ids(own)) if own is not None else set()
	offers = [o for o in A.offer_ids(assort) if o not in known]
	if own is None:
		notes.append(f"The base game's assort of {ws.gamedata.trader_name(trader)} isn't in the game data read ({ws.sources()['database']}), so every offer is packaged: an offer the trader has already would be doubled.")
	elif len(offers) < len(A.offer_ids(assort)):
		notes.append(f"{len(A.offer_ids(assort)) - len(offers)} offers the base game's {ws.gamedata.trader_name(trader)} sells already aren't packaged.")
	if not offers:
		return {}, notes
	out = A.empty_assort()
	for offer in offers:
		out["items"] += A.offer_parts(assort, offer)
		if offer in assort["barter_scheme"]:
			out["barter_scheme"][offer] = assort["barter_scheme"][offer]
		if offer in assort["loyal_level_items"]:
			out["loyal_level_items"][offer] = assort["loyal_level_items"][offer]
	return {trader: out}, notes
