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
from .inventory import Inventory, InventoryError
from .loot import Pickup, roll_for
from .vec import Vec2
from .vitals import Vitals
from .world import World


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
        """Advance one tick. Returns whatever the UI should react to.

        Order matters and is deliberate:

        1. The player's vitals tick first (i-frames count down, stamina regens).
        2. Enemies decide and move.
        3. Only then does a landed attack become damage.

        If damage were applied before the i-frame counter decremented, a 20-tick
        window would behave like 19 ticks on some ticks and 21 on others.
        """
        self.tick_count += 1
        frame_events: list[str] = []

        if not self.player.vitals.alive:
            frame_events.append("player_dead")
            self.events.extend(frame_events)
            return frame_events

        self.player.vitals.tick()

        if self.boss is not None:
            frame_events.extend(self._step_boss(world))
            if self.boss.defeated:
                # Covers the case where the kill happened outside step() entirely:
                # the player is owed the unlock line even if no tick saw it happen.
                frame_events.extend(self._boss_defeat_events())
                frame_events.extend(self._award_boss_loot())

        for enemy in self.enemies:
            if not enemy.body.vitals.alive:
                # A body killed outside this loop (a melee swing) still emits the
                # death event and still pays its loot - exactly once.
                if id(enemy) not in self._death_seen:
                    self._death_seen.add(id(enemy))
                    frame_events.append("enemy_died")
                    frame_events.extend(self._award_loot(enemy))
                continue
            enemy_events = enemy.tick(self.player.pos, world)
            if "enemy_died" in enemy_events:
                self._death_seen.add(id(enemy))
                frame_events.extend(self._award_loot(enemy))
            if "enemy_attack_lands" in enemy_events:
                hit = self._resolve_hit(enemy)
                if hit.health_lost > 0:
                    frame_events.append("player_damaged")
                if not self.player.vitals.alive:
                    frame_events.append("player_died")
                # keep the enemy's own event too; the UI may animate the swing
            frame_events.extend(enemy_events)

        frame_events.extend(self._collect_pickups())
        self.events.extend(frame_events)
        return frame_events

    def _step_boss(self, world: World | None) -> list[str]:
        """Advance the boss and let its landed patterns hit the player.

        The boss used to emit ``boss_attack_slam`` and nothing else - the same
        dead end enemy attacks had before this loop existed. Boss damage now goes
        through exactly the same ``Vitals.take_damage`` path, so i-frames, death
        and the "damage ignored" events behave identically.

        The damage is read from the telegraph *before* ticking, because
        ``BossFight.tick`` clears both the telegraph and ``active_pattern`` on the
        tick the attack lands. Reading afterwards silently yields nothing, which
        would look exactly like a boss that never hurts anyone.
        """
        boss = self.boss
        if boss is None:
            return []
        pending_damage = boss.telegraph.damage if boss.telegraph is not None else 0
        was_defeated = boss.defeated
        events = boss.tick(self.player.pos)

        if boss.defeated:
            # The killing blow may have been dealt by boss.apply_damage(), which runs
            # its own tick() and swallows that tick's events. So the defeat is reported
            # from the *flag*, not from whatever event list happens to reach us:
            # `tick()`'s own lines are dropped to avoid saying it twice.
            fresh = [e for e in events if e not in ("boss_defeated", "boss_arena_unlocked")]
            return fresh + self._boss_defeat_events()

        landed = [e for e in events if e.startswith("boss_attack_")]
        if not landed:
            return events
        if pending_damage <= 0:
            # A landed pattern with no readable damage means the boss module
            # changed shape; failing loudly beats shipping a harmless boss.
            raise EncounterError(
                "a boss attack landed but its telegraph carried no damage; "
                "boss damage must be read from the telegraph before tick()"
            )

        lost = self.player.vitals.take_damage(pending_damage)
        events.extend(self.player.vitals.events)
        self.hits.append(
            EnemyHit(
                enemy="forest_guardian",
                damage=pending_damage,
                health_lost=lost,
                player_health=self.player.vitals.health,
            )
        )
        if lost > 0:
            events.append("player_damaged")
        if not self.player.vitals.alive:
            events.append("player_died")
        return events

    def _boss_defeat_events(self) -> list[str]:
        """The defeat/unlock events, guaranteed to be reported once per fight."""
        if self._boss_defeat_reported:
            return []
        self._boss_defeat_reported = True
        return ["boss_defeated", "boss_arena_unlocked"]

    def _award_boss_loot(self) -> list[str]:
        """Pay the boss table exactly once, when the fight is actually won.

        `BossFight.defeated` is the single source of truth (`_on_death` is its only
        writer), so this cannot double-pay even though `step()` sees the flag every
        tick afterwards.
        """
        boss = self.boss
        if boss is None or id(boss) in self._loot_awarded:
            return []
        if not self.award_loot:
            return []
        if self.items is None or self.rng is None:
            raise EncounterError(
                "boss loot cannot be awarded without items and rng; "
                "construct the encounter with both or set award_loot=False"
            )
        self._loot_awarded.add(id(boss))
        drops = roll_for(self.boss_loot_table, self.rng, self.items)
        for drop in drops:
            drop.pos = boss.body.pos
        self.pickups.extend(drops)
        # No defeat line here: `_boss_defeat_events` owns that, exactly once. Two
        # owners produced 'boss_defeated' twice in the log, which a UI would read
        # as two victories.
        events: list[str] = []
        if not drops:
            events.append("boss_dropped_nothing")
        events.extend("boss_dropped_" + d.item_id for d in drops)
        return events

    def _award_loot(self, enemy: Enemy) -> list[str]:
        """Roll the enemy's table once, at its body position.

        Requires ``items`` and ``rng`` to be configured; a silent no-drop would
        make "the loot table is not wired" look like "the roll failed".
        """
        key = id(enemy)
        if key in self._loot_awarded:
            return []
        if not self.award_loot:
            # Checked before the wiring check: an arena that intentionally pays
            # nothing must not have to supply an item table it will never use.
            return []
        if self.items is None or self.rng is None:
            raise EncounterError(
                "loot cannot be awarded without items and rng; "
                "construct the encounter with both or set award_loot=False"
            )
        drops = award_loot_for(enemy, self.items, self.rng, self._loot_awarded)
        self.pickups.extend(drops)
        if not drops:
            return ["enemy_dropped_nothing"]
        return ["enemy_dropped_" + drop.item_id for drop in drops]

    def _collect_pickups(self) -> list[str]:
        """Magnet-collect anything within reach. Full bag leaves the item on the floor."""
        if self.inventory is None:
            return []
        self.pickups, events = collect_nearby(
            self.pickups, self.player.pos, self.inventory, self.blocked_pickups
        )
        return events

    def _resolve_hit(self, enemy: Enemy) -> EnemyHit:
        damage = enemy.profile.damage
        lost = self.player.vitals.take_damage(damage)
        # Vitals records why it refused the damage; surface that, do not swallow it.
        frame_events = list(self.player.vitals.events)
        self.events.extend(frame_events)
        hit = EnemyHit(
            enemy=enemy.profile.id,
            damage=damage,
            health_lost=lost,
            player_health=self.player.vitals.health,
        )
        self.hits.append(hit)
        return hit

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
