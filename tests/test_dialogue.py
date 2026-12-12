"""Phase 5 logic: dialogue trees, gated choices and repeat rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.aether_sim.content import ContentError
from tools.aether_sim.dialogue import (
    DialogueError,
    DialogueRunner,
    DialogueTree,
    Line,
    load_dialogue_tree,
)

ROOT = Path(__file__).resolve().parent.parent
SARC = ROOT / "data" / "dialogue" / "npc_saro_act1.json"
MIRA = ROOT / "data" / "dialogue" / "npc_mira_act1.json"


def test_saro_tree_loads_and_all_links_are_valid() -> None:
    tree = load_dialogue_tree(SARC)
    assert tree.npc == "npc_saro"
    assert tree.entry == "first_meet"


def test_mira_tree_loads_and_all_links_are_valid() -> None:
    tree = load_dialogue_tree(MIRA)
    assert tree.npc == "npc_mira"


def test_meeting_saro_sets_the_quest_flag() -> None:
    runner = DialogueRunner(load_dialogue_tree(SARC))
    runner.advance()
    assert "met_saro" in runner.flags


def test_first_meet_line_is_once_only() -> None:
    tree = load_dialogue_tree(SARC)
    runner = DialogueRunner(tree)
    runner.advance()
    assert "first_meet" in runner.seen
    line = tree.lines["first_meet"]
    assert line.repeat == "once"


def test_gated_line_is_skipped_not_shown_empty() -> None:
    """'after_guardian' requires guardian_defeated; without the flag it must not display."""
    tree = load_dialogue_tree(SARC)
    runner = DialogueRunner(tree)
    runner.current = "after_guardian"
    runner.advance()
    assert runner.finished is True


def test_choice_requires_flag_before_it_is_visible() -> None:
    tree = load_dialogue_tree(MIRA)
    runner = DialogueRunner(tree)
    runner.current = "final_choice"
    assert runner.visible_choices() == []  # no guardian_defeated / mira_map_found yet

    runner.flags.update({"guardian_defeated", "mira_map_found"})
    ids = {c.id for c in runner.visible_choices()}
    assert ids == {"open_the_map", "keep_the_map"}


def test_selecting_a_hidden_choice_raises() -> None:
    runner = DialogueRunner(load_dialogue_tree(MIRA))
    runner.current = "final_choice"
    with pytest.raises(DialogueError, match="not available"):
        runner.choose("open_the_map")


def test_choices_are_not_both_taken() -> None:
    tree = load_dialogue_tree(MIRA)
    runner = DialogueRunner(tree)
    runner.current = "final_choice"
    runner.flags.update({"guardian_defeated", "mira_map_found"})
    runner.choose("open_the_map")
    assert "map_public" in runner.flags
    assert "map_private" not in runner.flags


def test_choice_consequence_is_a_flag() -> None:
    tree = load_dialogue_tree(MIRA)
    runner = DialogueRunner(tree)
    runner.current = "final_choice"
    runner.flags.update({"guardian_defeated", "mira_map_found"})
    runner.choose("keep_the_map")
    assert "map_private" in runner.flags


def test_unknown_choice_id_raises() -> None:
    runner = DialogueRunner(load_dialogue_tree(MIRA))
    runner.current = "final_choice"
    with pytest.raises(DialogueError, match="no choice"):
        runner.choose("become_a_wizard")


def test_dangling_next_line_is_rejected_at_load(tmp_path: Path) -> None:
    import json

    payload = {
        "schema_version": 1,
        "dialogue": {
            "id": "broken",
            "npc": "x",
            "entry": "a",
            "lines": [
                {"id": "a", "speaker": "x", "text_key": "k", "next_line": "ghost"}
            ],
        },
    }
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(DialogueError, match="missing next_line"):
        load_dialogue_tree(path)


def test_missing_entry_line_is_rejected() -> None:
    with pytest.raises(DialogueError, match="entry"):
        DialogueTree(id="t", npc="x", entry="nope", lines={"a": Line(id="a", speaker="x", text_key="k")})


def test_wrong_schema_version_is_rejected(tmp_path: Path) -> None:
    import json

    path = tmp_path / "v2.json"
    path.write_text(json.dumps({"schema_version": 2, "dialogue": {}}), encoding="utf-8")
    with pytest.raises(ContentError, match="schema_version"):
        load_dialogue_tree(path)


def test_line_cannot_have_choices_and_a_next_line() -> None:
    from tools.aether_sim.dialogue import Choice

    with pytest.raises(DialogueError, match="both choices"):
        Line(
            id="x",
            speaker="s",
            text_key="k",
            next_line="y",
            choices=(Choice(id="c", text_key="ck", goto="y"),),
        )
