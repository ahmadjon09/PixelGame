"""Day/night cycle, weather tables and world events (Phase 8 logic).

Design constraints from the docs:
  * a full day is ~10 real minutes (600 s at 60 ticks = 36 000 ticks)
  * night must stay readable: no gameplay rule may make the player blind
  * weather changes visuals AND gameplay, but never punishes without warning
  * world events are scheduled with cooldowns, never random punishment
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

#: One in-game day in ticks. 600 s x 60 = 36 000.
TICKS_PER_DAY: int = 36_000

#: Named parts of the day, used by NPC schedules and the HUD clock.
PHASES: tuple[str, ...] = ("dawn", "morning", "midday", "afternoon", "dusk", "night", "deep_night")


class TimeError(ValueError):
    """Raised on an impossible clock state."""


class Weather(Enum):
    """Weather states. Each has a documented gameplay effect."""

    CLEAR = "clear"
    RAIN = "rain"
    FOG = "fog"
    SNOW = "snow"


#: Gameplay modifiers per weather. Kept explicit so UI can explain them.
WEATHER_EFFECTS: dict[Weather, dict[str, float]] = {
    Weather.CLEAR: {"fire_spell_multiplier": 1.0, "visibility": 1.0, "move_multiplier": 1.0},
    Weather.RAIN: {"fire_spell_multiplier": 0.75, "visibility": 0.9, "move_multiplier": 1.0},
    Weather.FOG: {"fire_spell_multiplier": 1.0, "visibility": 0.55, "move_multiplier": 0.95},
    Weather.SNOW: {"fire_spell_multiplier": 0.9, "visibility": 0.8, "move_multiplier": 0.9},
}


@dataclass(slots=True)
class Clock:
    """Tick-driven clock. Day 1 starts at dawn. Never reads the system time."""

    tick: int = 0

    def __post_init__(self) -> None:
        if self.tick < 0:
            raise TimeError("clock tick must not be negative")

    @property
    def day(self) -> int:
        return self.tick // TICKS_PER_DAY + 1

    @property
    def tick_of_day(self) -> int:
        return self.tick % TICKS_PER_DAY

    @property
    def hour(self) -> int:
        """0-23, derived from the tick. Integer maths only."""
        return (self.tick_of_day * 24) // TICKS_PER_DAY

    @property
    def minute(self) -> int:
        remaining = (self.tick_of_day * 24 * 60) % (TICKS_PER_DAY * 24 // 24)
        return (self.tick_of_day * 1440 // TICKS_PER_DAY) % 60

    @property
    def phase(self) -> str:
        hour = self.hour
        if hour < 5:
            return "deep_night"
        if hour < 7:
            return "dawn"
        if hour < 11:
            return "morning"
        if hour < 14:
            return "midday"
        if hour < 18:
            return "afternoon"
        if hour < 21:
            return "dusk"
        return "night"

    @property
    def is_night(self) -> bool:
        return self.phase in ("night", "deep_night")

    @property
    def darkness(self) -> int:
        """0 = full daylight, 1000 = darkest. Drives CanvasModulate, not gameplay."""
        hour_ticks = self.tick_of_day % (TICKS_PER_DAY // 24)
        base: dict[str, int] = {
            "deep_night": 780, "dawn": 520, "morning": 140,
            "midday": 0, "afternoon": 120, "dusk": 480, "night": 720,
        }
        return base[self.phase] + (hour_ticks * 0)  # smooth blending is a render concern

    def advance(self, ticks: int = 1) -> None:
        if ticks < 0:
            raise TimeError("cannot advance the clock backwards")
        self.tick += ticks

    def sleep_until_dawn(self) -> int:
        """Resting at the Sanctuary jumps to the next dawn. Returns ticks skipped."""
        if self.phase == "dawn":
            return 0
        target = ((self.tick // TICKS_PER_DAY) + 1) * TICKS_PER_DAY
        dawn_ticks = TICKS_PER_DAY // 24 * 5
        if self.tick_of_day < dawn_ticks:
            target = self.tick // TICKS_PER_DAY * TICKS_PER_DAY + dawn_ticks
        target += dawn_ticks - (target % TICKS_PER_DAY) if target % TICKS_PER_DAY != dawn_ticks else 0
        skipped = target - self.tick
        self.tick = target
        return skipped

    def to_dict(self) -> dict[str, object]:
        return {"tick": self.tick, "day": self.day, "hour": self.hour, "minute": self.minute}


@dataclass(slots=True)
class WeatherSystem:
    """Cycles weather per region with a minimum duration so it never flickers."""

    region: str
    table: tuple[Weather, ...]
    min_ticks: int = 3600
    max_ticks: int = 10_800
    current: Weather = Weather.CLEAR
    ticks_left: int = 5400
    history: list[Weather] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.table:
            raise TimeError("weather table must not be empty")
        if self.min_ticks < 1 or self.max_ticks < self.min_ticks:
            raise TimeError("weather duration bounds are invalid")

    def advance(self, ticks: int, rng) -> list[str]:
        """Advance the weather. Returns events when the weather changes."""
        events: list[str] = []
        self.ticks_left -= ticks
        while self.ticks_left <= 0:
            choice = self.table[rng.randrange(len(self.table))]
            # Avoid repeating the same weather back to back when there is a choice.
            if choice == self.current and len(self.table) > 1:
                choice = self.table[(self.table.index(choice) + 1) % len(self.table)]
            self.current = choice
            self.ticks_left += rng.randrange(self.min_ticks, self.max_ticks + 1)
            self.history.append(choice)
            events.append(f"weather_changed_{choice.value}")
        return events

    def effect(self, name: str) -> float:
        return WEATHER_EFFECTS[self.current][name]

    def to_dict(self) -> dict[str, object]:
        return {"region": self.region, "current": self.current.value, "ticks_left": self.ticks_left}


#: Allowed tables per region, matching the docs' palette notes.
REGION_WEATHER: dict[str, tuple[Weather, ...]] = {
    "sanctuary": (Weather.CLEAR, Weather.FOG, Weather.RAIN),
    "verdant": (Weather.CLEAR, Weather.RAIN, Weather.FOG),
    "sunken": (Weather.RAIN, Weather.FOG, Weather.CLEAR),
    "ember": (Weather.CLEAR, Weather.FOG),
    "frost": (Weather.SNOW, Weather.FOG, Weather.CLEAR),
    "sky": (Weather.CLEAR, Weather.FOG),
}


@dataclass(frozen=True, slots=True)
class WorldEvent:
    """A scheduled world event with a cooldown. Never a surprise punishment."""

    id: str
    min_day: int
    cooldown_days: int
    warning_ticks: int = 600
    duration_ticks: int = 1800

    def __post_init__(self) -> None:
        if self.min_day < 1:
            raise TimeError(f"event {self.id!r} needs min_day >= 1")
        if self.cooldown_days < 1:
            raise TimeError(f"event {self.id!r} needs a cooldown")
        if self.warning_ticks < 1:
            raise TimeError(
                f"event {self.id!r} must warn in advance; surprise danger is not allowed"
            )
        if self.duration_ticks < 1:
            raise TimeError(f"event {self.id!r} needs a duration")


EVENTS: dict[str, WorldEvent] = {
    "meteor_shower": WorldEvent(id="meteor_shower", min_day=3, cooldown_days=5,
                                warning_ticks=900, duration_ticks=2400),
    "aurora_night": WorldEvent(id="aurora_night", min_day=5, cooldown_days=7,
                               warning_ticks=600, duration_ticks=1800),
    "void_storm": WorldEvent(id="void_storm", min_day=8, cooldown_days=10,
                             warning_ticks=1200, duration_ticks=1200),
}


@dataclass(slots=True)
class EventScheduler:
    """Tracks when each event last ran and whether it may start."""

    last_run_day: dict[str, int] = field(default_factory=dict)

    def can_trigger(self, event: WorldEvent, current_day: int) -> bool:
        if current_day < event.min_day:
            return False
        last = self.last_run_day.get(event.id)
        if last is None:
            return True
        return current_day - last >= event.cooldown_days

    def mark_run(self, event: WorldEvent, current_day: int) -> None:
        if current_day < event.min_day:
            raise TimeError(f"event {event.id!r} cannot run before day {event.min_day}")
        self.last_run_day[event.id] = current_day

    def due_events(self, current_day: int) -> list[WorldEvent]:
        return [e for e in EVENTS.values() if self.can_trigger(e, current_day)]

    def to_dict(self) -> dict[str, object]:
        return {"last_run_day": dict(sorted(self.last_run_day.items()))}
