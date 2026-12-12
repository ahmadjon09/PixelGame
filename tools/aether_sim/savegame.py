"""One versioned save envelope for every system (Phase 10 logic).

The project grew a dozen stateful systems — quests, inventory, vitals, clock,
weather, world events, the chest, farm plots, boss flags. Each owns its own
serialisation, but **the player's save is a single versioned document**, so a
reload never has to guess which slot holds which piece of progress.

This module owns the guarantees the docs ask for:

* a versioned envelope with explicit, tested migrations;
* a checksum, so a truncated or hand-edited file is refused instead of half-loaded;
* a backup written before every overwrite, with one recovery attempt on load.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .content import ItemDatabase
from .crafting import Chest, Plot
from .inventory import Inventory
from .state import GameState, StateError
from .timeofday import REGION_WEATHER, Clock, EventScheduler, Weather, WeatherSystem

#: Envelope version. Bumped whenever the document shape changes.
SAVE_VERSION: int = 2

#: Oldest envelope this build can still open (it migrates upward from here).
MIN_SUPPORTED_VERSION: int = 1

#: Default weather region when a save predates the field.
DEFAULT_REGION: str = "sanctuary"


class SaveError(RuntimeError):
    """Raised when a save cannot be verified, migrated or read."""


@dataclass(slots=True)
class WorldFlags:
    """Cross-system boolean flags: bosses, story beats, unlocked stations."""

    flags: set[str] = field(default_factory=set)

    def set(self, flag: str) -> None:
        if not flag:
            raise SaveError("flag name must not be empty")
        self.flags.add(flag)

    def has(self, flag: str) -> bool:
        return flag in self.flags

    def to_dict(self) -> dict[str, Any]:
        return {"flags": sorted(self.flags)}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "WorldFlags":
        return cls(flags={str(f) for f in raw.get("flags", [])})


@dataclass(slots=True)
class SaveData:
    """Everything that must survive a quit, as one JSON-friendly document."""

    game: GameState = field(default_factory=GameState)
    inventory: Inventory | None = None
    clock: Clock = field(default_factory=Clock)
    weather: str = DEFAULT_REGION
    weather_current: str = Weather.CLEAR.value
    weather_ticks_left: int = 5400
    flags: WorldFlags = field(default_factory=WorldFlags)
    chest: Chest = field(default_factory=Chest)
    plots: list[Plot] = field(default_factory=list)
    scheduler: EventScheduler = field(default_factory=EventScheduler)

    # -- weather helpers -----------------------------------------------------

    def weather_system(self) -> WeatherSystem:
        """Rebuild the live weather object from the stored fields."""
        return WeatherSystem(
            region=self.weather,
            table=REGION_WEATHER[self.weather],
            current=Weather(self.weather_current),
            ticks_left=self.weather_ticks_left,
        )

    def adopt_weather(self, system: WeatherSystem) -> None:
        """Pull the live weather object's state back into the envelope."""
        self.weather = system.region
        self.weather_current = system.current.value
        self.weather_ticks_left = system.ticks_left

    # -- serialisation -------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SAVE_VERSION,
            "game": self.game.to_save(),
            "inventory": self.inventory.to_dict() if self.inventory else None,
            "clock": {"tick": self.clock.tick},
            "weather": {
                "region": self.weather,
                "current": self.weather_current,
                "ticks_left": self.weather_ticks_left,
            },
            "flags": self.flags.to_dict(),
            "chest": {
                "capacity": self.chest.capacity,
                "stacks": [list(s) if s else None for s in self.chest.stacks],
            },
            "plots": [
                {
                    "seed_item": p.seed_item,
                    "growth_ticks": p.growth_ticks,
                    "stage": p.stage,
                }
                for p in self.plots
            ],
            "scheduler": self.scheduler.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any], items: ItemDatabase) -> "SaveData":
        version = int(raw.get("version", 0))
        if not MIN_SUPPORTED_VERSION <= version <= SAVE_VERSION:
            raise SaveError(
                f"unsupported save version {version}; "
                f"this build reads {MIN_SUPPORTED_VERSION}..{SAVE_VERSION}"
            )
        raw = _migrate(raw, version)

        game_raw = raw.get("game")
        if not isinstance(game_raw, dict):
            raise SaveError("save is missing the game section")
        try:
            game = GameState.from_save(game_raw)
        except StateError as exc:
            raise SaveError(f"quest progress is unreadable: {exc}") from exc

        weather_raw = raw.get("weather", {})
        region = str(weather_raw.get("region", DEFAULT_REGION))
        if region not in REGION_WEATHER:
            raise SaveError(f"unknown weather region {region!r}")
        current = str(weather_raw.get("current", Weather.CLEAR.value))
        if current not in {w.value for w in REGION_WEATHER[region]}:
            raise SaveError(f"weather {current!r} is not valid in region {region!r}")

        data = cls(
            game=game,
            clock=Clock(tick=int(raw["clock"]["tick"])),
            weather=region,
            weather_current=current,
            weather_ticks_left=int(weather_raw.get("ticks_left", 5400)),
            flags=WorldFlags.from_dict(raw.get("flags", {})),
            scheduler=EventScheduler(
                last_run_day={
                    str(k): int(v)
                    for k, v in raw.get("scheduler", {}).get("last_run_day", {}).items()
                }
            ),
        )

        inv_raw = raw.get("inventory")
        if inv_raw:
            data.inventory = Inventory.from_dict(inv_raw, items)

        chest_raw = raw.get("chest", {})
        chest = Chest(capacity=int(chest_raw.get("capacity", 40)))
        stacks = chest_raw.get("stacks", [])
        if len(stacks) != chest.capacity:
            raise SaveError("chest slot count does not match its capacity")
        for index, stack in enumerate(stacks):
            if stack:
                chest.stacks[index] = (str(stack[0]), int(stack[1]))
        data.chest = chest

        for plot_raw in raw.get("plots", []):
            plot = Plot(seed_item=str(plot_raw["seed_item"]))
            plot.advance(int(plot_raw.get("growth_ticks", 0)))
            if "stage" in plot_raw and int(plot_raw["stage"]) != plot.stage:
                raise SaveError(
                    f"plot stage {plot_raw['stage']} contradicts its growth timer "
                    f"({plot.stage}); the save was edited"
                )
            data.plots.append(plot)

        return data


def _migrate(raw: dict[str, Any], version: int) -> dict[str, Any]:
    """Bring an older envelope up to the current shape. Never guesses silently."""
    if version == SAVE_VERSION:
        return raw
    if version == MIN_SUPPORTED_VERSION:
        # v1 held only the quest log; every other system starts at its defaults.
        return {
            "version": SAVE_VERSION,
            "game": raw.get("game", {}),
            "clock": {"tick": 0},
            "weather": {"region": DEFAULT_REGION, "current": Weather.CLEAR.value,
                        "ticks_left": 5400},
            "flags": {"flags": []},
            "chest": {"capacity": 40, "stacks": [None] * 40},
            "plots": [],
            "scheduler": {"last_run_day": {}},
            "inventory": None,
        }
    raise SaveError(f"no migration path from save version {version}")


#: Paths the engine will use. Kept here so tests and the GDScript port agree.
SAVE_PATH: str = "user://savegame.json"
BACKUP_PATH: str = "user://savegame.backup.json"


def checksum(payload: dict[str, Any]) -> str:
    """Stable hash of the save body, excluding the checksum field itself."""
    body = {k: v for k, v in payload.items() if k != "checksum"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def encode(data: SaveData) -> dict[str, Any]:
    """Serialise with an attached checksum."""
    payload = data.to_dict()
    payload["checksum"] = checksum(payload)
    return payload


def decode(payload: dict[str, Any], items: ItemDatabase) -> SaveData:
    """Verify, then load. A corrupt save is an error, never a guess."""
    stored = payload.get("checksum")
    if not stored:
        raise SaveError("save is missing its checksum")
    if stored != checksum(payload):
        raise SaveError("save checksum mismatch - the file is corrupted or was edited")
    try:
        return SaveData.from_dict(payload, items)
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, SaveError):
            raise
        raise SaveError(f"save structure is invalid: {exc}") from exc


class SaveStore:
    """In-memory stand-in for the engine's file layer, so the logic stays testable.

    The GDScript port swaps ``read``/``write`` for ``FileAccess``; checksum,
    backup and recovery above that boundary are identical.
    """

    def __init__(self) -> None:
        self.files: dict[str, str] = {}

    def write(self, path: str, payload: dict[str, Any]) -> None:
        if path in self.files and path != BACKUP_PATH:
            self.files[BACKUP_PATH] = self.files[path]
        self.files[path] = json.dumps(payload, sort_keys=True)

    def read(self, path: str) -> dict[str, Any]:
        if path not in self.files:
            raise SaveError(f"no save at {path}")
        try:
            return json.loads(self.files[path])
        except json.JSONDecodeError as exc:
            raise SaveError(f"save at {path} is not valid JSON: {exc}") from exc

    def save(self, path: str, data: SaveData) -> None:
        self.write(path, encode(data))

    def load_with_recovery(self, items: ItemDatabase) -> SaveData:
        """Load the main save; on corruption fall back to the backup exactly once."""
        try:
            return decode(self.read(SAVE_PATH), items)
        except SaveError as primary:
            try:
                return decode(self.read(BACKUP_PATH), items)
            except SaveError:
                raise SaveError(
                    f"primary save failed ({primary}) and no usable backup exists"
                ) from primary
