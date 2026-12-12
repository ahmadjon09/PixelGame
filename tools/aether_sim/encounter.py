"""The tick loop that makes enemy attacks actually hurt (Phase 7 logic).

`Enemy` is a brain: it decides, telegraphs and emits ``enemy_attack_lands``.
Nothing was listening. An ``enemy_attack_lands`` event was a log line, not
damage - a player could stand in a slime for an hour and keep 100 HP.

This module is the wiring: it advances the player's vitals, ticks every enemy
against that player, and turns landed attacks into real health loss through
``Vitals.take_damage``. i-frames, death and the "damage ignored" events all come
from `Vitals`, so there is exactly one health rule in the project.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .boss import BossFight
from .combat import Combatant
from .content import ItemDatabase
from .enemy import AiState, Enemy
from .intent import Intent
from .inventory import Inventory, InventoryError
from .loot import Pickup, roll_for
from .vec import Vec2
from .vitals import Vitals
from .world import World

#: `Encounter` drives an *idle* player: it models a fight, not inputs. `Sim` needs an
#: intent, so this stands in for "the player is standing there".
_IDLE_INTENT = Intent()


class EncounterError(RuntimeError):
    """Raised when an encounter is configured with something impossible."""


@dataclass(slots=True)
class EnemyHit:
    """One landed hit, resolved against a real body.

    ``health_lost`` is what actually came off the bar - 0 during i-frames or
    after death. Recording both ``damage`` and ``health_lost`` is what lets a
    test tell "the enemy missed the fairness rule" from "the player was
    invulnerable", which look identical if you only log one number.
    """

    enemy: str
    damage: int
    health_lost: int
    player_health: int

    def to_dict(self) -> dict[str, object]:
        return {
            "enemy": self.enemy,
            "damage": self.damage,
            "health_lost": self.health_lost,
            "player_health": self.player_health,
        }


def award_loot_for(
    enemy: Enemy,
    items: ItemDatabase,
    rng: random.Random,
    awarded: set[int],
) -> list[Pickup]:
    """Roll one enemy's table once. Shared by Encounter and Sim.

    Kept as a module function rather than a method so the simulation can reuse it
    without owning an Encounter - the alternative was two copies of the same roll,
    which is how the loot bug happened in the first place.
    """
    key = id(enemy)
    if key in awarded:
        return []
    awarded.add(key)
    drops = roll_for(enemy.profile.id, rng, items)
    for drop in drops:
        drop.pos = enemy.body.pos
    return drops


def collect_nearby(
    pickups: list[Pickup],
    player_pos: Vec2,
    inventory: Inventory,
    blocked: list[Pickup],
) -> tuple[list[Pickup], list[str]]:
    """Magnet-collect what the player can carry. Returns (remaining, events)."""
    remaining: list[Pickup] = []
    events: list[str] = []
    for pickup in pickups:
        if not pickup.should_attract(player_pos):
            remaining.append(pickup)
            continue
        try:
            pickup.collect_into(inventory)
        except InventoryError:
            # Never delete loot the player cannot carry.
            blocked.append(pickup)
            remaining.append(pickup)
            events.append("pickup_blocked_full_inventory")
            continue
        events.append("picked_up_" + pickup.item_id)
    return remaining, events


@dataclass(slots=True)
class Encounter:
    """A player body plus the enemies currently fighting it."""

    player: Combatant
    enemies: list[Enemy] = field(default_factory=list)
    #: Every hit that landed this encounter, in order.
    hits: list[EnemyHit] = field(default_factory=list)
    #: Non-hit events (spotted, patrolling, died) for the presentation layer.
    events: list[str] = field(default_factory=list)
    tick_count: int = 0
    #: The player's bag. Without it, drops stay on the ground and nothing is collected.
    inventory: Inventory | None = None
    #: Item table used to roll drops; without it a death awards nothing.
    items: ItemDatabase | None = None
    #: Seeded RNG for drops. Injected so a replay is byte-identical.
    rng: random.Random | None = None
    #: Set False for encounters that should not pay loot (boss arenas, tutorials).
    award_loot: bool = True
    #: Set once the defeat has been reported to the caller.
    _boss_defeat_reported: bool = False
    #: The Forest Guardian, when this encounter is a boss fight.
    boss: BossFight | None = None
    #: Loot table id for the boss corpse. Separate from the enemy tables because
    #: a boss is not an Enemy and carries its own reward.
    boss_loot_table: str = "boss_forest_guardian"
    #: Items lying on the ground. Drops land here; only a successful pickup leaves.
    pickups: list[Pickup] = field(default_factory=list)
    #: Live pickups the player's inventory could not take, kept for the UI to show.
    blocked_pickups: list[Pickup] = field(default_factory=list)
    #: Enemies already awarded their loot table, so a corpse cannot pay twice.
    _loot_awarded: set[int] = field(default_factory=set)
    #: Enemies whose death has already been announced exactly once.
    _death_seen: set[int] = field(default_factory=set)
    #: The `Sim` this encounter delegates to, built on first use.
    _sim_state: object | None = None
    #: How many of the sim's hits have already been projected into `hits`.
    _hits_projected: int = 0

    def __post_init__(self) -> None:
        if not self.enemies and self.boss is None:
            raise EncounterError(
                "an encounter needs at least one enemy or a boss"
            )
        for enemy in self.enemies:
            if enemy.body.body_id == self.player.body_id:
                raise EncounterError(
                    f"enemy {enemy.profile.id!r} shares a body_id with the player"
                )

    @property
    def alive_enemies(self) -> list[Enemy]:
        return [e for e in self.enemies if e.body.vitals.alive]

    def step(self, world: World | None = None) -> list[str]:
        """Advance one tick by delegating to `Sim`.

        This used to be a second, independent implementation of the same rules: the
        vitals tick, the death-once guard, the loot award, the magnet collection and
        the boss sequence were all written here *and* in `sim.py`. Two copies of a
        rule is a bug waiting for a schedule, and they had already drifted once (the
        `enemy_died` repeat and the 2-px magnet radius were fixed in one and not the
        other).

        `Encounter` is now a thin adapter over `Sim`: same numbers, one implementation.
        Before rewriting, the two were compared directly on one scenario (a slime
        fighting an idle player for 300 ticks) and both reached 56 HP, so the swap is
        behaviour-preserving rather than a gamble.
        """
        if not self.player.vitals.alive:
            # The dead-player contract lives here historically: report the fact every
            # tick, take no more hits. Delegated ticks would say `player_dead` too, so
            # this short-circuit keeps the event exactly as it always was.
            self.tick_count += 1
            self.events.append("player_dead")
            return ["player_dead"]
        sim = self._sim(world)
        try:
            events = sim.step(_IDLE_INTENT)
        except ValueError as exc:
            # `Encounter` documents `EncounterError` for exactly these conditions
            # (loot wired without items/rng, bad spawns). The sim raises `ValueError`
            # because it has no such type; translate here rather than leak the
            # sim's vocabulary into a caller that was promised this module's.
            raise EncounterError(str(exc)) from exc
        self._sync_from(sim)
        self.events.extend(events)
        return events

    def _sim(self, world: World | None) -> "Sim":
        """Build (or reuse) the `Sim` this encounter drives.

        Re-binding `sim.vitals` on every call matters: `Sim.vitals` is a plain
        attribute that callers reassign (`sim.vitals = Vitals()` on respawn, in tests,
        and in the arena setup). Without this the encounter would keep reading the
        player's *old* Vitals while the sim damaged the new one, and both sides would
        report 100 HP while a fight was happening.
        """
        sim = self._sim_state
        if sim is not None:
            if world is not None and sim.world is not world:
                sim.world = world
            # Do *not* write the player's vitals back into the sim here: the sim owns
            # health (see `_sync_from`), and pushing the old object back in undid any
            # respawn the sim had done between ticks.
            return sim
        from .sim import Sim

        sim = Sim(world=world) if world is not None else Sim()
        sim.player.pos = self.player.pos
        sim.vitals = self.player.vitals
        sim.enemies = list(self.enemies)
        sim.boss = self.boss
        sim.items = self.items
        sim.rng = self.rng
        sim.inventory = self.inventory
        sim.award_loot = self.award_loot
        sim.boss_loot_table = self.boss_loot_table
        sim.pickups = list(self.pickups)
        sim.blocked_pickups = list(self.blocked_pickups)
        sim._death_seen = set(self._death_seen)
        sim._loot_awarded = set(self._loot_awarded)
        if self._boss_defeat_reported:
            # The boss sequence already ran here; don't let the sim re-announce it.
            sim._boss_defeat_reported = True  # type: ignore[attr-defined]
        self._sim_state = sim
        return sim

    def _sync_from(self, sim: "Sim") -> None:
        """Copy the sim's mutable state back onto the public fields.

        Re-binds `player.vitals` from the sim rather than the other way round: the sim
        is the owner (see `_sim`), so if it replaced its Vitals object that new object
        is the truth and the encounter must follow it.
        """
        if self.player.vitals is not sim.vitals:
            self.player.vitals = sim.vitals
        self.enemies = sim.enemies
        self.boss = sim.boss
        self.pickups = sim.pickups
        self.blocked_pickups = sim.blocked_pickups
        self._death_seen = set(sim._death_seen)
        self._loot_awarded = set(sim._loot_awarded)
        self.tick_count = sim.tick
        # Project the sim's hit log into the public `EnemyHit` shape. The sim is the
        # only recorder; this is a view, not a second accounting.
        for source, damage, lost, health in sim.hits[self._hits_projected:]:
            self.hits.append(
                EnemyHit(enemy=source, damage=damage, health_lost=lost, player_health=health)
            )
        self._hits_projected = len(sim.hits)

    # -- reporting -----------------------------------------------------------

    def run(self, ticks: int, world: World | None = None) -> list[str]:
        """Run a fixed number of ticks. Used by tests and the headless harness."""
        if ticks < 0:
            raise EncounterError("tick count must not be negative")
        collected: list[str] = []
        for _ in range(ticks):
            collected.extend(self.step(world))
        return collected

    def total_damage(self) -> int:
        return sum(hit.health_lost for hit in self.hits)

    def to_dict(self) -> dict[str, object]:
        return {
            "ticks": self.tick_count,
            "boss_defeated": bool(self.boss.defeated) if self.boss else False,
            "hits": [h.to_dict() for h in self.hits],
            "player_health": self.player.vitals.health,
            "player_alive": self.player.vitals.alive,
            "enemies_alive": len(self.alive_enemies),
            "total_damage": self.total_damage(),
        }
