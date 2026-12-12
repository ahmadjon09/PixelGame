"""Phase 10 logic: full save/load, migrations, corruption recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.aether_sim.content import ItemDatabase, QuestDatabase
from tools.aether_sim.crafting import Chest, Plot
from tools.aether_sim.inventory import Inventory
from tools.aether_sim.savegame import (
    BACKUP_PATH,
    SAVE_PATH,
    SAVE_VERSION,
    SaveData,
    SaveError,
    SaveStore,
    WorldFlags,
    checksum,
    decode,
    encode,
)
from tools.aether_sim.state import GameState, run_chain
from tools.aether_sim.timeofday import REGION_WEATHER, Clock, Weather

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ItemDatabase.load(ROOT / "data" / "items" / "items_core.json")
QUESTS = QuestDatabase.load(ROOT / "data" / "quests" / "act1_verdant.json")


def _wood_item() -> str:
    """A stackable item id that exists in the shipped item database."""
    for item_id, item in ITEMS.items.items():
        if item.stack_max > 1:
            return item_id
    raise AssertionError("item database has no stackable item")


def _sample() -> SaveData:
    log = run_chain(QUESTS, ["v01_beacon", "v02_shards"])
    inv = Inventory(items=ITEMS, capacity=8)
    stackable = _wood_item()
    inv.add(stackable, 3)
    chest = Chest(capacity=4)
    chest.stacks[0] = (stackable, 2)
    plot = Plot(seed_item=stackable)
    plot.advance(7500)
    flags = WorldFlags()
    flags.set("guardian_defeated")
    return SaveData(
        game=GameState(quest_log=log),
        inventory=inv,
        clock=Clock(tick=12345),
        weather="verdant",
        weather_current=Weather.RAIN.value,
        weather_ticks_left=900,
        flags=flags,
        chest=chest,
        plots=[plot],
    )


def test_round_trip_preserves_every_system() -> None:
    original = _sample()
    restored = decode(encode(original), ITEMS)
    assert restored.game.quest_log.completed == original.game.quest_log.completed
    assert restored.inventory is not None
    assert restored.inventory.to_dict() == original.inventory.to_dict()
    assert restored.clock.tick == 12345
    assert restored.weather == "verdant"
    assert restored.weather_current == Weather.RAIN.value
    assert restored.weather_ticks_left == 900
    assert restored.flags.has("guardian_defeated")
    assert restored.chest.total_of(_wood_item()) == 2
    assert restored.plots[0].growth_ticks == 7500
    assert restored.plots[0].stage > 0


def test_weather_object_survives_a_reload() -> None:
    """The live WeatherSystem must be rebuildable, not just its three strings."""
    restored = decode(encode(_sample()), ITEMS)
    system = restored.weather_system()
    assert system.region == "verdant"
    assert system.current is Weather.RAIN
    assert system.ticks_left == 900
    assert system.table == REGION_WEATHER["verdant"]


def test_weather_can_be_pulled_back_from_the_live_object() -> None:
    data = _sample()
    system = data.weather_system()
    system.current = Weather.FOG
    system.ticks_left = 42
    data.adopt_weather(system)
    restored = decode(encode(data), ITEMS)
    assert restored.weather_current == Weather.FOG.value
    assert restored.weather_ticks_left == 42


def test_double_save_is_byte_identical() -> None:
    """Load -> save must not drift, or 'reload and continue' slowly rewrites the game."""
    payload = encode(_sample())
    assert encode(decode(payload, ITEMS)) == payload


def test_checksum_detects_a_hand_edited_save() -> None:
    payload = encode(_sample())
    payload["clock"]["tick"] = 999_999
    with pytest.raises(SaveError, match="checksum mismatch"):
        decode(payload, ITEMS)


def test_checksum_is_stable_across_runs() -> None:
    payload = encode(_sample())
    assert checksum(payload) == checksum(payload)


def test_missing_checksum_is_rejected() -> None:
    payload = encode(_sample())
    del payload["checksum"]
    with pytest.raises(SaveError, match="missing its checksum"):
        decode(payload, ITEMS)


def test_v1_save_is_migrated() -> None:
    """Version 1 held only quest progress; the player must not lose it."""
    v1 = {
        "version": 1,
        "game": {
            "version": 1,
            "quest_log": {
                "active": [],
                "completed": ["v01_beacon"],
                "objective_progress": {},
                "flags": [],
                "granted_rewards": ["v01_beacon"],
            },
        },
    }
    payload = json.loads(json.dumps(v1))
    payload["checksum"] = checksum(payload)
    restored = decode(payload, ITEMS)
    assert restored.game.quest_log.completed == ["v01_beacon"]
    assert restored.clock.tick == 0
    assert restored.weather == "sanctuary"


def test_future_version_is_rejected() -> None:
    payload = encode(_sample())
    payload["version"] = SAVE_VERSION + 1
    payload["checksum"] = checksum(payload)
    with pytest.raises(SaveError, match="unsupported save version"):
        decode(payload, ITEMS)


def test_weather_from_another_region_is_rejected() -> None:
    payload = encode(_sample())
    payload["weather"]["current"] = "snow"  # not in the verdant table
    payload["checksum"] = checksum(payload)
    with pytest.raises(SaveError, match="not valid in region"):
        decode(payload, ITEMS)


def test_edited_plot_stage_is_caught() -> None:
    """A stage that contradicts its growth timer means someone edited the file."""
    payload = encode(_sample())
    payload["plots"][0]["stage"] = 0
    payload["checksum"] = checksum(payload)
    with pytest.raises(SaveError, match="contradicts its growth timer"):
        decode(payload, ITEMS)


def test_truncated_json_is_reported_clearly() -> None:
    store = SaveStore()
    store.files[SAVE_PATH] = '{"version": 2, "game":'
    with pytest.raises(SaveError, match="not valid JSON"):
        store.load_with_recovery(ITEMS)


def test_corrupt_primary_recovers_from_backup() -> None:
    """The docs demand a backup. This proves the fallback actually happens."""
    store = SaveStore()
    good = encode(_sample())
    store.write(SAVE_PATH, good)
    store.write(SAVE_PATH, good)  # second write moves the first into the backup
    store.files[SAVE_PATH] = '{"version": 2, "game": broken'
    restored = store.load_with_recovery(ITEMS)
    assert restored.clock.tick == 12345


def test_no_backup_and_corrupt_primary_fails_loudly() -> None:
    store = SaveStore()
    store.files[SAVE_PATH] = "not json at all"
    with pytest.raises(SaveError, match="no usable backup"):
        store.load_with_recovery(ITEMS)


def test_backup_is_written_before_overwriting() -> None:
    store = SaveStore()
    store.write(SAVE_PATH, {"version": 2, "marker": 1})
    store.write(SAVE_PATH, {"version": 2, "marker": 2})
    assert json.loads(store.files[BACKUP_PATH])["marker"] == 1


def test_save_store_round_trip() -> None:
    store = SaveStore()
    store.save(SAVE_PATH, _sample())
    assert store.load_with_recovery(ITEMS).clock.tick == 12345


def test_unknown_item_blocks_the_load() -> None:
    payload = encode(_sample())
    payload["inventory"]["stacks"][0] = {"item_id": "ghost_item", "count": 1}
    payload["checksum"] = checksum(payload)
    with pytest.raises(Exception, match="unknown item"):
        decode(payload, ITEMS)
