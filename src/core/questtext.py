"""The text a quest carries itself, and what the program calls a quest.

Since SPT 5.0 the base game's quests hold their text in all languages under "localization", and the game shows that over
the locale's. Quests made with this program keep theirs in the locale file, in every version.
"""

LOCALIZATION = "localization"  # {language: {locale key: text}}

# Keys of a quest that are this program's own: the server ignores them (SPT 5.0) or only holds them (4.1), so they are no problem
OWN_KEYS = ("QuestName",)


def own_text(quest):
	"""{language: {locale key: text}} a quest carries itself ({} when it has none)."""
	own = quest.get(LOCALIZATION) if isinstance(quest, dict) else None
	return {language: entries for language, entries in own.items() if isinstance(entries, dict)} if isinstance(own, dict) else {}


def split_quest_text(quests):
	"""({quest id: the quest without its own text}, {language: {key: text}}). The quests given are not changed."""
	plain, texts = {}, {}
	for quest_id, quest in quests.items():
		if not isinstance(quest, dict) or LOCALIZATION not in quest:
			plain[quest_id] = quest
			continue
		plain[quest_id] = {key: value for key, value in quest.items() if key != LOCALIZATION}
		for language, entries in own_text(quest).items():
			texts.setdefault(language, {}).update(entries)
	return plain, texts


def quest_label(quest, default=""):
	"""What the program calls a quest: its QuestName (SPT 5.0's own quests have none), else the name in its own text, else
	`default`."""
	if not isinstance(quest, dict):
		return default
	if quest.get("QuestName"):
		return str(quest["QuestName"])
	own = own_text(quest)
	for entries in ([own["en"]] if "en" in own else []) + list(own.values()):
		if entries.get(f"{quest.get('_id')} name"):
			return entries[f"{quest.get('_id')} name"]
	return default
