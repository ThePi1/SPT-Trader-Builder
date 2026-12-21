"""The app's saved composite items from the command line (`composites list / show / make / remove`), kept in the same
file as the Composite items tab (core.library), and used by specs and offers once saved."""

import json

from core import library
from tests.test_cli import BOLTS, plain_program, project, run  # noqa: F401 (fixtures)

M4A1, MAGAZINE = "5447a9cd4bdc2dbd208b4567", "55d4887d4bdc2d962f8b4570"


def _saved():
	return json.loads(library.LIBRARY_FILE.read_text(encoding="utf-8"))


def test_a_composite_item_is_made_listed_used_and_removed(project, capsys, tmp_path):
	base = ("--project", project, "composites")
	code, made = run(capsys, *base, "make", "--name", "My M4", "--item", M4A1, "--mod", f"mod_magazine={MAGAZINE}")
	assert code == 0 and not library.LIBRARY_FILE.exists() and made["parts"] == 2 and made["main"] == "Colt M4A1 5.56x45 assault rifle"
	assert made["items"][1]["parentId"] == made["items"][0]["_id"] and made["items"][1]["slotId"] == "mod_magazine"
	code, made = run(capsys, *base, "make", "--name", "My M4", "--item", M4A1, "--mod", f"mod_magazine={MAGAZINE}", "--write")
	assert code == 0 and [e["name"] for e in _saved().values()] == ["My M4"]
	code, listed = run(capsys, *base, "list")
	assert code == 0 and [(r["name"], r["parts"]) for r in listed["composites"]] == [("My M4", 2)]
	code, shown = run(capsys, *base, "show", "my m4")
	assert code == 0 and shown["items"][1]["name"]
	code, added = run(capsys, "--project", project, "offers", "add", "--composite", "My M4", "--price", "90000")
	assert code == 0 and added["offer"]["tpl"] == M4A1 and added["offer"]["parts"] == 2  # (specs and offers can use it now)
	code, failed = run(capsys, *base, "make", "--name", "My M4", "--item", "Bolts")
	assert code == 1 and "already" in failed["error"]
	code, removed = run(capsys, *base, "remove", "My M4", "--write")
	assert code == 0 and removed["removed"]["name"] == "My M4" and _saved() == {}


def test_a_composite_item_is_copied_from_another_or_read_from_parts(project, capsys, tmp_path):
	base = ("--project", project, "composites", "make")
	code, failed = run(capsys, *base, "--name", "x")
	assert code == 1 and "--from" in failed["error"]
	parts = tmp_path / "parts.json"
	parts.write_text(json.dumps([{"_id": "a" * 24, "_tpl": BOLTS}]), encoding="utf-8")
	code, made = run(capsys, *base, "--name", "Bolt pile", "--parts", parts, "--write")
	assert code == 0 and made["items"][0]["_tpl"] == BOLTS and made["items"][0]["_id"] != "a" * 24  # (new ids)
	code, copied = run(capsys, *base, "--name", "Another pile", "--from", "Bolt pile", "--write")
	assert code == 0 and copied["items"][0]["_tpl"] == BOLTS and len(_saved()) == 2
	parts.write_text(json.dumps([{"_id": "b" * 24, "_tpl": 123}]), encoding="utf-8")  # (a template that is no id)
	code, made = run(capsys, *base, "--name", "Broken", "--parts", parts)
	assert code == 0 and any(p["level"] == "error" for p in made["problems"])
	code, failed = run(capsys, *base, "--name", "Broken", "--parts", parts, "--write")
	assert code == 1 and "--force" in failed["error"] and len(_saved()) == 2
