#!/usr/bin/env python3
"""Render ``project.godot`` from the tested configuration (P0-04).

The configuration lives in ``tools/aether_sim/config/input_map.py`` where it is
covered by tests. This script turns it into the file Godot reads, so the engine
settings can never drift from the tested values.

Usage:
    python tools/gen_project_settings.py           # write project.godot
    python tools/gen_project_settings.py --check   # fail if it is out of date
    python tools/gen_project_settings.py --stdout  # print, do not write
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.aether_sim.config.input_map import (  # noqa: E402
    ACTIONS,
    LAYERS,
    PHYSICS_TICKS_PER_SECOND,
    RENDERER,
    STRETCH_ASPECT,
    STRETCH_MODE,
    VIEWPORT_HEIGHT,
    VIEWPORT_WIDTH,
)

HEADER = """; AETHERFALL - project.godot
;
; GENERATED FILE - do not hand-edit.
; Source of truth: tools/aether_sim/config/input_map.py (validated by tests).
; Regenerate with: python tools/gen_project_settings.py
;
; Engine: Godot 4.8-stable (pinned - see docs/ENVIRONMENT.md)

"""


def _godot_key(name: str) -> str:
    """Map a friendly key name to Godot's InputEventKey representation."""
    special = {
        "SPACE": "32",
        "TAB": "4194306",
        "ESCAPE": "4194305",
        "SHIFT": "4194325",
        "UP": "4194320",
        "DOWN": "4194322",
        "LEFT": "4194319",
        "RIGHT": "4194321",
        "MOUSE_LEFT": "mouse_button=1",
        "MOUSE_RIGHT": "mouse_button=2",
    }
    if name in special:
        return special[name]
    if len(name) == 1 and name.isalpha():
        return str(ord(name.lower()))
    if len(name) == 1 and name.isdigit():
        # A digit maps to its ASCII code, exactly as a letter does: Godot's
        # `KEY_1` is 0x31. Added with the dialogue branch keys, where "press 1" is
        # the only way to pick a choice without a mouse.
        return str(ord(name))
    if name.startswith("KP_") and len(name) == 4 and name[3].isdigit():
        # Keypad digits. Godot's KEY_KP_1 is 4194433; the nine keys are consecutive.
        return str(4194433 + (int(name[3]) - 1))
    raise ValueError(f"no Godot mapping known for key {name!r}")


def _input_event_line(key: str) -> str:
    mapped = _godot_key(key)
    if mapped.startswith("mouse_button="):
        return (
            'Object(InputEventMouseButton,"resource_local_to_scene":false,'
            '"resource_name":"","device":-1,"window_id":0,"alt_pressed":false,'
            '"shift_pressed":false,"ctrl_pressed":false,"meta_pressed":false,'
            f'"button_mask":0,"position":Vector2(0, 0),"global_position":Vector2(0, 0),'
            f'"factor":1.0,"button_index":{mapped.split("=")[1]},"canceled":false,'
            '"pressed":false,"double_click":false,"script":null)'
        )
    return (
        'Object(InputEventKey,"resource_local_to_scene":false,"resource_name":"",'
        '"device":-1,"window_id":0,"alt_pressed":false,"shift_pressed":false,'
        '"ctrl_pressed":false,"meta_pressed":false,"pressed":false,"keycode":0,'
        f'"physical_keycode":{mapped},"key_label":0,"unicode":0,"location":0,'
        '"echo":false,"script":null)'
    )


def render() -> str:
    """Build the full project.godot text."""
    lines: list[str] = [HEADER]
    lines.append("config_version=5\n")
    lines.append("[application]\n")
    lines.append('config/name="AETHERFALL"')
    lines.append('config/description="Echoes of the Shattered Heart"')
    lines.append('config/features=PackedStringArray("4.8", "GL Compatibility")')
    lines.append("run/main_scene=\"res://scenes/game.tscn\"\n")

    lines.append("[display]\n")
    lines.append(f"window/size/viewport_width={VIEWPORT_WIDTH}")
    lines.append(f"window/size/viewport_height={VIEWPORT_HEIGHT}")
    lines.append("window/stretch/mode=\"canvas_items\"" if STRETCH_MODE == "canvas_items" else f"window/stretch/mode=\"{STRETCH_MODE}\"")
    lines.append(f'window/stretch/aspect="{STRETCH_ASPECT}"\n')

    lines.append("[input]\n")
    for action_name in sorted(ACTIONS):
        spec = ACTIONS[action_name]
        deadzone = spec.get("deadzone", 0.5)
        lines.append(f'{action_name}={{\n"deadzone": {float(deadzone)},\n"events": [')
        events = [_input_event_line(str(k)) for k in spec["keys"]]  # type: ignore[union-attr]
        lines.append(",\n".join(events))
        lines.append("]\n}")
    lines.append("")

    lines.append("[layer_names]\n")
    for layer_name, number in sorted(LAYERS.items(), key=lambda item: item[1]):
        lines.append(f'2d_physics/layer_{number}="{layer_name}"')
    lines.append("")

    lines.append("[physics]\n")
    lines.append("common/physics_ticks_per_second=60" if PHYSICS_TICKS_PER_SECOND == 60 else f"common/physics_ticks_per_second={PHYSICS_TICKS_PER_SECOND}")
    lines.append("2d/default_gravity=0.0\n")

    lines.append("[rendering]\n")
    lines.append(f'renderer/rendering_method="{RENDERER}"')
    lines.append("textures/canvas_textures/default_texture_filter=0\n")

    lines.append("[editor]\n")
    lines.append("plugins/enabled=PackedStringArray()\n")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate project.godot from tested config")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args(argv)

    text = render()
    target = ROOT / "project.godot"

    if args.stdout:
        print(text)
        return 0

    if args.check:
        if not target.is_file():
            print("FAIL: project.godot is missing", file=sys.stderr)
            return 1
        if target.read_text(encoding="utf-8") != text:
            print("FAIL: project.godot is out of date - regenerate it", file=sys.stderr)
            return 1
        print("OK: project.godot matches the tested configuration")
        return 0

    target.write_text(text, encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
