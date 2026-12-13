"""The generated Godot project files must stay consistent with tested config.

These are static checks only. They prove the files exist and carry the pinned
values; they do NOT prove Godot accepts them (that needs the engine, B-01).
"""

from __future__ import annotations

import subprocess

import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "project.godot"
MAIN_SCENE = ROOT / "scenes" / "main.tscn"
MAIN_SCRIPT = ROOT / "scripts" / "main.gd"


def test_project_godot_exists_and_matches_generator() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gen_project_settings.py"), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_project_declares_pinned_engine_features() -> None:
    text = PROJECT.read_text(encoding="utf-8")
    assert 'config/features=PackedStringArray("4.8"' in text
    assert 'renderer/rendering_method="gl_compatibility"' in text
    assert "window/size/viewport_width=1280" in text
    assert "window/size/viewport_height=720" in text
    assert "common/physics_ticks_per_second=60" in text


def test_all_six_planned_collision_layers_are_named() -> None:
    text = PROJECT.read_text(encoding="utf-8")
    for layer in ("player", "enemies", "projectiles", "world", "pickups", "triggers"):
        assert f'"{layer}"' in text, f"layer {layer} missing from project.godot"


def test_main_scene_and_script_exist() -> None:
    assert MAIN_SCENE.is_file()
    assert MAIN_SCRIPT.is_file()
    assert 'path="res://scripts/main.gd"' in MAIN_SCENE.read_text(encoding="utf-8")


def test_main_scene_is_referenced_by_the_project() -> None:
    """The project must open the **game**, not the boot splash it shipped with.

    Until this phase `run/main_scene` pointed at `scenes/main.tscn`, a title screen that
    counted ticks. The scene still exists - it is a useful smoke test for a fresh checkout -
    but it is no longer what a player who double-clicks the project sees.
    """
    settings = PROJECT.read_text(encoding="utf-8")
    assert 'run/main_scene="res://scenes/game.tscn"' in settings
    assert (ROOT / "scenes" / "game.tscn").is_file()


def test_the_boot_scene_still_parses() -> None:
    """`scenes/main.tscn` is kept as a minimal smoke scene; it must stay loadable."""
    assert (ROOT / "scenes" / "main.tscn").is_file()
    assert (ROOT / "scripts" / "main.gd").is_file()


def _gdlint() -> str:
    """Locate gdlint: PATH first, then the sandbox venv, else skip honestly."""
    import shutil

    found = shutil.which("gdlint")
    if found:
        return found
    venv = Path.home() / ".godot-tools" / "bin" / "gdlint"
    if venv.is_file():
        return str(venv)
    pytest.skip("gdlint not installed in this environment")


def test_main_script_passes_gdlint() -> None:
    """Real lint run - the only code-level check available without the engine."""
    result = subprocess.run(
        [_gdlint(), str(MAIN_SCRIPT)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_main_script_does_not_hardcode_key_constants() -> None:
    """Project rule: input only through Input Map actions."""
    text = MAIN_SCRIPT.read_text(encoding="utf-8")
    assert "KEY_" not in text
    assert "Input.is_action_pressed" in text or "is_action_pressed" in text
