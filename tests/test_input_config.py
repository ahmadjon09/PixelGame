"""P0-04 - input map and collision layers validated as configuration."""

from __future__ import annotations

import pytest

from tools.aether_sim.config.input_map import (
    ACTIONS,
    LAYERS,
    PHYSICS_TICKS_PER_SECOND,
    InputMapError,
    bitmask,
    validate_input_map,
    validate_layers,
)
from tools.aether_sim.intent import KNOWN_ACTIONS
from tools.aether_sim.player import TICK_RATE


def test_shipped_input_map_is_valid() -> None:
    validate_input_map(ACTIONS)


def test_shipped_layers_are_valid() -> None:
    validate_layers(LAYERS)


def test_physics_rate_matches_the_simulation_tick_rate() -> None:
    """A mismatch here would make every timing window behave differently in-engine."""
    assert PHYSICS_TICKS_PER_SECOND == TICK_RATE == 60


def test_every_simulation_action_is_in_the_input_map() -> None:
    missing = KNOWN_ACTIONS - set(ACTIONS)
    assert not missing, f"simulation actions missing from the input map: {sorted(missing)}"


def test_movement_actions_exist_for_all_four_directions() -> None:
    for action in ("move_up", "move_down", "move_left", "move_right"):
        assert action in ACTIONS


def test_duplicate_key_binding_is_rejected() -> None:
    broken = {"a": {"keys": ["Q"], "deadzone": 0.5}, "b": {"keys": ["Q"], "deadzone": 0.5}}
    with pytest.raises(InputMapError, match="bound to both"):
        validate_input_map(broken)


def test_action_without_keys_is_rejected() -> None:
    with pytest.raises(InputMapError, match="no keys"):
        validate_input_map({"a": {"keys": [], "deadzone": 0.5}})


def test_bad_deadzone_is_rejected() -> None:
    with pytest.raises(InputMapError, match="deadzone"):
        validate_input_map({"a": {"keys": ["Q"], "deadzone": 1.5}})


def test_layer_collision_numbers_are_rejected() -> None:
    with pytest.raises(InputMapError, match="share number"):
        validate_layers({"a": 1, "b": 1})


def test_bitmask_is_correct() -> None:
    assert bitmask("player") == 1
    assert bitmask("player", "enemies") == 0b11
    assert bitmask("triggers") == 1 << 5


def test_unknown_layer_in_bitmask_is_rejected() -> None:
    with pytest.raises(InputMapError, match="unknown layer"):
        bitmask("nope")
