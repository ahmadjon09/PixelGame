"""Input map and collision layers as data (P0-04).

Why data and not just ``project.godot``: the engine cannot run in this sandbox,
so an input map written only into ``project.godot`` would be unverifiable text.
Here it is a typed value with tests, and ``tools/gen_project_settings.py``
renders it into ``project.godot`` when the engine is available — one source of
truth, two consumers.

Nothing in the simulation may use key codes. Adapters map physical keys to the
action names below (contract C1).
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Logical actions. Names are stable and referenced by data files.
ACTIONS: dict[str, dict[str, object]] = {
    "move_up": {"keys": ["W", "UP"], "deadzone": 0.2},
    "move_down": {"keys": ["S", "DOWN"], "deadzone": 0.2},
    "move_left": {"keys": ["A", "LEFT"], "deadzone": 0.2},
    "move_right": {"keys": ["D", "RIGHT"], "deadzone": 0.2},
    "sprint": {"keys": ["SHIFT"], "deadzone": 0.5},
    "dash": {"keys": ["SPACE"], "deadzone": 0.5},
    "attack": {"keys": ["MOUSE_LEFT", "J"], "deadzone": 0.5},
    "reflect": {"keys": ["MOUSE_RIGHT", "K"], "deadzone": 0.5},
    "spell": {"keys": ["Q"], "deadzone": 0.5},
    "interact": {"keys": ["E"], "deadzone": 0.5},
    "inventory": {"keys": ["I", "TAB"], "deadzone": 0.5},
    "quest_log": {"keys": ["L"], "deadzone": 0.5},
    "map": {"keys": ["M"], "deadzone": 0.5},
    "pause": {"keys": ["ESCAPE", "P"], "deadzone": 0.5},
    # Dialogue branches. A conversation cannot be `advance`d past a choice - that is the
    # rule that stops Mira's ending being skipped - so the player needs a way to say
    # "the second one" without a mouse, and the HUD needs a key to promise.
    "choice_1": {"keys": ["1", "KP_1"], "deadzone": 0.5},
    "choice_2": {"keys": ["2", "KP_2"], "deadzone": 0.5},
    "choice_3": {"keys": ["3", "KP_3"], "deadzone": 0.5},
    # Restart after death. The simulation has no respawn rule on purpose - that is the
    # caller's job - so the caller needs a key.
    "restart": {"keys": ["R"], "deadzone": 0.5},
}

#: Collision layer numbers. 1-based because Godot's UI is 1-based.
LAYERS: dict[str, int] = {
    "player": 1,
    "enemies": 2,
    "projectiles": 3,
    "world": 4,
    "pickups": 5,
    "triggers": 6,
    "interactable": 7,
}

#: Physics tick rate. Fixed, matches the simulation's TICK_RATE.
PHYSICS_TICKS_PER_SECOND: int = 60

#: Window and stretch settings from the master plan.
VIEWPORT_WIDTH: int = 1280
VIEWPORT_HEIGHT: int = 720
STRETCH_MODE: str = "canvas_items"
STRETCH_ASPECT: str = "expand"
RENDERER: str = "gl_compatibility"


class InputMapError(ValueError):
    """Raised when the input configuration itself is invalid."""


def validate_input_map(actions: dict[str, dict[str, object]]) -> None:
    """Check the map is internally consistent.

    Catches the class of mistake that is invisible until the game runs: a binding
    used twice for unrelated actions, an empty action, or a bad deadzone.
    """
    if not actions:
        raise InputMapError("input map is empty")

    seen_keys: dict[str, str] = {}
    for name, spec in actions.items():
        if not name:
            raise InputMapError("action name must not be empty")
        if not name.replace("_", "").isalnum() or name != name.lower():
            raise InputMapError(f"action name {name!r} must be lowercase snake_case")

        keys = spec.get("keys")
        if not isinstance(keys, list) or not keys:
            raise InputMapError(f"action {name!r} has no keys")
        for key in keys:
            if not isinstance(key, str) or not key:
                raise InputMapError(f"action {name!r} has an invalid key {key!r}")
            owner = seen_keys.get(key)
            if owner is not None and owner != name:
                raise InputMapError(f"key {key!r} is bound to both {owner!r} and {name!r}")
            seen_keys[key] = name

        deadzone = spec.get("deadzone", 0.5)
        if not isinstance(deadzone, (int, float)) or not 0.0 <= float(deadzone) <= 1.0:
            raise InputMapError(f"action {name!r} has an invalid deadzone {deadzone!r}")


def validate_layers(layers: dict[str, int]) -> None:
    """Every layer is a unique 1-based number inside Godot's 32-bit range."""
    if not layers:
        raise InputMapError("no collision layers defined")
    used: dict[int, str] = {}
    for name, number in layers.items():
        if not 1 <= number <= 32:
            raise InputMapError(f"layer {name!r} has out-of-range number {number}")
        if number in used:
            raise InputMapError(f"layers {used[number]!r} and {name!r} share number {number}")
        used[number] = name


def bitmask(*layer_names: str) -> int:
    """Godot collision mask for the given layer names."""
    mask = 0
    for name in layer_names:
        if name not in LAYERS:
            raise InputMapError(f"unknown layer {name!r}")
        mask |= 1 << (LAYERS[name] - 1)
    return mask


def simulation_actions() -> frozenset[str]:
    """Action names the simulation itself knows about (see intent.KNOWN_ACTIONS)."""
    return frozenset({"interact", "attack", "dash", "inventory", "pause"})


validate_input_map(ACTIONS)
validate_layers(LAYERS)
