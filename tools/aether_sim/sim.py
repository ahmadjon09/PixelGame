"""The simulation: the single place where AETHERFALL's rules live.

Contract (docs/HARNESS_SPEC.md C0-C3):
  * no wall-clock, no rendering, no input devices, no network
  * state advances only through ``step(intent)``
  * the same scenario + seed always produces the same state

This module must stay portable to GDScript without behavioural change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import random

from .animation import AnimState
from .boss import BossFight
from .combat import Combatant, MeleeAttack, resolve_melee
from .content import ItemDatabase
from .encounter import award_loot_for, collect_nearby
from .enemy import Enemy
from .inventory import Inventory
from .loot import Pickup, roll_for
from .intent import Intent
from .npc import NpcRoster
from .player import DASH_I_FRAMES_TICKS, TICK_RATE, Player
from .triggers import TriggerMap
from .vec import MILLI, Vec2
from .vitals import ATTACK_COOLDOWN_TICKS, ATTACK_COST, DASH_COST, Vitals
from .world import TILE_MILLI, World

#: The player's body id. `_player_combatant` builds it with 0; triggers use the
#: same constant so the two cannot drift apart.
PLAYER_BODY_ID: int = 0

#: Default world used by scenarios: a room with two pillars and a wall.
WORLD: World = World.from_ascii(
    [
        "####################",
        "#..................#",
        "#..................#",
        "#....##............#",
        "#....##............#",
        "#..................#",
        "#..................#",
        "#.............##...#",
        "#.............##...#",
        "#..................#",
        "####################",
    ],
    name="harness_room",
)


@dataclass(slots=True)
class Sim:
    """Deterministic world simulation.

    Attributes:
        world: Static geometry.
        player: The Warden.
        tick: Ticks elapsed since the scenario started.
        events: Ordered log of things the presentation layer should react to
            (``"blocked_x"``, ``"blocked_y"``, ``"attacked"``...). Data, not calls.
    """

    world: World = WORLD
    player: Player = field(default_factory=Player)
    anim: AnimState = field(default_factory=AnimState)
    tick: int = 0
    events: list[str] = field(default_factory=list)
    #: Enemies in the world. Empty means a pure movement scenario.
    enemies: list[Enemy] = field(default_factory=list)
    #: The player's health. Only ticked when there is something that can hurt them.
    vitals: Vitals = field(default_factory=Vitals)
    #: The swing currently in flight, if any.
    swing: MeleeAttack | None = None
    #: Loot on the ground, the player's bag, and the table that rolls drops.
    pickups: list[Pickup] = field(default_factory=list)
    blocked_pickups: list[Pickup] = field(default_factory=list)
    inventory: Inventory | None = None
    items: ItemDatabase | None = None
    rng: random.Random | None = None
    award_loot: bool = True
    #: Boss fight, when this sim is a boss arena.
    boss: BossFight | None = None
    #: Quest adapter. When set, simulation events advance quest objectives, so
    #: killing the guardian actually completes v04_guardian instead of only
    #: emitting an event nobody listens to.
    director: object | None = None
    #: Dialogue runner, when a conversation is open. Its completion is what
    #: satisfies `talk_to` objectives.
    dialogue: object | None = None
    #: Spatial triggers. When set, walking into an anchor fires `player_reached`
    #: once, instead of a test having to feed that event by hand.
    triggers: TriggerMap | None = None
    #: People standing in the world. When set, `interact` finds the nearest one in
    #: range and opens their conversation instead of only logging "interacted".
    npcs: NpcRoster | None = None
    #: The NPC the player is currently talking to, if any.
    talking_to: str | None = None
    #: Dialogue trees by id, so `interact` can open the conversation the NPC points
    #: at without a caller wiring a runner first.
    dialogue_trees: dict[str, object] | None = None
    boss_loot_table: str = "boss_forest_guardian"
    #: Ticks left before another swing may start.
    attack_cooldown: int = 0
    #: Corpses: where and when each enemy fell -- ``(name, x, y, tick)``.
    #:
    #: Dead enemies stay in `self.enemies` (their loot and death bookkeeping lives
    #: there) but they are invisible to anything drawing the world. Without a corpse
    #: record the presentation layer cannot show that a fight happened, and a player
    #: who looks away cannot tell whether the thing they hit died or walked off.
    corpses: list[tuple[str, int, int, int]] = field(default_factory=list)
    #: Every hit that has landed on the player: (source, damage, health_lost,
    #: player_health). Kept here because the presentation layer needs to know *what*
    #: hit the player, and `player_damaged` on its own names no attacker.
    hits: list[tuple[str, int, int, int]] = field(default_factory=list)
    #: Internal books: which corpses/ bosses already paid out, and whose death
    #: has already been announced.
    _loot_awarded: set[int] = field(default_factory=set)
    _death_seen: set[int] = field(default_factory=set)

    def place_player_at_tile(self, tile_x: int, tile_y: int) -> None:
        """Move the player to the centre of a tile. Test/scenario helper only.

        Refuses to place the player inside a solid tile: a spawn inside a wall is
        always a mistake, and silently allowing it would make later collision
        tests lie (found while fixing the headless collision scenario).
        """
        if self.world.is_solid_tile(tile_x, tile_y):
            raise ValueError(f"refusing to spawn inside a solid tile {(tile_x, tile_y)}")
        self.player.pos = Vec2(
            tile_x * TILE_MILLI + TILE_MILLI // 2,
            tile_y * TILE_MILLI + TILE_MILLI // 2,
        )

    @property
    def elapsed_seconds(self) -> int:
        """Whole seconds elapsed. Derived, never used for timing decisions."""
        return self.tick // TICK_RATE

    def step(self, intent: Intent) -> list[str]:
        """Advance exactly one fixed tick and return the events of that tick."""
        self.events = []
        if not self.vitals.alive:
            # A dead player does not act. The sim reports the fact once per tick as
            # `player_dead` (not `player_died`, which is the transition and must fire
            # exactly once) and does nothing else: no boss sequence, no enemy swings,
            # no loot, no triggers.
            #
            # This contract is shared with `Encounter`, which has carried it since
            # P3-01 and is what the presentation layer polls with. Two death
            # vocabularies in one project was the actual bug: the sim kept running the
            # fight with a corpse and appended `player_died` 47 times to a 2000-tick
            # boss fight.
            self.events.append("player_dead")
            self.tick += 1
            return ["player_dead"]
        if "dash" in intent.actions:
            self._try_dash(intent)

        sprinting = self._resolve_sprint(intent)
        delta = self.player.desired_delta(intent, sprinting=sprinting)
        resolved = self._resolve_move(delta)
        self.player.apply(intent, resolved)

        if intent.has_attack:
            self._begin_swing()
        if intent.has_interact:
            self._interact()

        self._check_triggers()
        self.player.tick_dash()
        self.events.extend(self._step_boss())
        self._advance_combat()
        self.events.extend(self._collect_loot())

        self.anim.update(1.0 / float(TICK_RATE), self.player.moving, self.player.facing)
        self.tick += 1
        self._feed_director()
        return list(self.events)

    def _interact(self) -> None:
        """Open a conversation with the nearest NPC in range, or report the miss.

        Same reach as melee (20 px): one "close enough" number for the whole game.
        A miss emits ``interacted_with_nothing`` rather than a silent no-op, because a
        button that does nothing is indistinguishable from a broken button.
        """
        if self.npcs is None:
            self.events.append("interacted")
            return
        npc = self.npcs.nearest(self.player.pos)
        if npc is None:
            self.events.append("interacted_with_nothing")
            return
        self.talking_to = npc.id
        self.events.append("talked_to_" + npc.id)
        self._open_dialogue(npc)

    def _open_dialogue(self, npc) -> None:
        """Open the NPC's conversation, if the trees were supplied.

        Kept separate and tolerant: a sim that has NPCs but no trees is a legitimate
        configuration (the roster is still useful for pacing and collision). What it
        must not do is silently pretend a conversation started.
        """
        if self.dialogue_trees is None:
            return
        tree = self.dialogue_trees.get(npc.dialogue_id)
        if tree is None:
            self.events.append("dialogue_missing_" + npc.dialogue_id)
            return
        from .dialogue import DialogueRunner

        flags = set(self.director.log.flags) if self.director is not None else set()
        self.dialogue = DialogueRunner(tree=tree, flags=flags)  # type: ignore[arg-type]

    def _check_triggers(self) -> None:
        """Emit ``reached_<anchor>`` when the player walks into an anchor.

        The event carries the anchor id, which is also the quest target, so
        `_feed_director` can hand it to the director without a lookup table. Firing
        is edge-triggered and once-only per body - see `TriggerZone.enter`.
        """
        if self.triggers is None:
            return
        for zone_id in self.triggers.entering(PLAYER_BODY_ID, self.player.pos):
            self.events.append(self.REACHED_PREFIX + zone_id)

    #: Prefix that turns a trigger event into a `player_reached` quest event.
    REACHED_PREFIX: str = "reached_"
    #: Prefix that turns a pickup event into a `collected` quest event.
    PICKUP_PREFIX: str = "picked_up_"

    def _feed_director(self) -> None:
        """Hand this tick's events to the quest adapter, if one is attached.

        The target is inferred from the event that fired, because the simulation
        should not have to know quest ids. `boss_defeated` means the guardian;
        `picked_up_<item>` becomes a `collected` event for that item, which is what
        objectives like ``shard_woods`` are waiting for.
        """
        if self.director is None:
            return
        feed: list[tuple[str, str, int]] = []
        for event in list(self.events):
            if event == "boss_defeated":
                name = self.boss.body.name if self.boss else "boss_forest_guardian"
                feed.append((event, name, 1))
            elif event.startswith(self.PICKUP_PREFIX):
                item_id = event[len(self.PICKUP_PREFIX):]
                feed.append(("collected", item_id, 1))
            elif event.startswith(self.REACHED_PREFIX):
                anchor_id = event[len(self.REACHED_PREFIX):]
                feed.append(("player_reached", anchor_id, 1))
        dialogue_event = self.dialogue.completed_event() if self.dialogue is not None else None
        if dialogue_event:
            feed.append((dialogue_event, self.dialogue.npc_target(), 1))  # type: ignore[union-attr]
            # Report the conversation exactly once, then close it. `completed_event`
            # returns "talked_to" for as long as `finished` stays true, so every tick the
            # conversation stayed open re-fed the same event. `progress_objective` clamps,
            # which is why nothing broke - but it meant a finished conversation silently
            # satisfied a *later* `talk_to` objective that happened to match the target,
            # because the log was still active by then.
            self.dialogue = None
            self.talking_to = None

        for event, target, amount in feed:
            completed = self.director.feed([event], target=target, amount=amount)  # type: ignore[attr-defined]
            self.events.extend("quest_completed_" + q for q in completed)

    # -- combat --------------------------------------------------------------

    def _player_combatant(self) -> Combatant:
        """The player as a hittable body, built fresh so position is always current."""
        return Combatant(name="player", vitals=self.vitals, pos=self.player.pos, body_id=0)

    def _resolve_sprint(self, intent: Intent) -> bool:
        """Decide whether this tick is a sprint tick, and charge stamina for it.

        A sprint is a *held* mode, unlike dash: the intent says "sprint" every tick
        the key is down. It is denied when the player is standing still (nothing to
        sprint into), dashing, dead, or out of stamina - and the denial is reported
        so the HUD can flash the bar instead of silently ignoring the key.
        """
        self.player.sprinting = False
        if "sprint" not in intent.actions:
            return False
        if intent.move_x == 0 and intent.move_y == 0:
            self.events.append("sprint_refused_standing_still")
            return False
        if self.player.is_dashing:
            self.events.append("sprint_refused_dashing")
            return False
        if not self.vitals.can_sprint:
            self.events.append("sprint_refused_stamina")
            return False
        self.player.sprinting = True
        self.events.append("sprinting")
        return True

    def _step_boss(self) -> list[str]:
        """Advance the boss and let its landed patterns hit the player.

        Same rule as P7-07: damage is read from the telegraph *before* ticking,
        because `BossFight.tick` clears it on the landing frame.
        """
        # The boss's own vitals must tick. `Vitals.take_damage` sets 20 ticks of i-frames on
        # every hit, and only `Vitals.tick` ever decrements them - so a body whose vitals are
        # never ticked becomes permanently invulnerable after the **first** hit it takes.
        # That was the guardian: one swing landed, and every swing after it did nothing
        # forever. The player's vitals tick in `_advance_combat`; an enemy's are ticked
        # inside `Enemy.tick`. This was the missing third case, and it is invisible to any
        # test that kills the boss by calling `apply_damage` once with a number larger than
        # its health pool - which is exactly what every boss test did.
        boss = self.boss
        if boss is None:
            return []
        boss.body.vitals.tick()
        pending = boss.telegraph.damage if boss.telegraph is not None else 0
        events = boss.tick(self.player.pos)
        if boss.defeated:
            events.extend(self._award_boss_loot())

        landed = [e for e in events if e.startswith("boss_attack_")]
        if not landed:
            return events
        if pending <= 0:
            raise ValueError(
                "a boss attack landed with no telegraph damage; damage must be "
                "read before tick()"
            )
        lost = self.vitals.take_damage(pending)
        events.extend(self.vitals.events)
        source = self.boss.body.name if self.boss else "boss"
        self.hits.append((source, pending, lost, self.vitals.health))
        if lost > 0:
            events.append("player_damaged")
        if not self.vitals.alive:
            events.append("player_died")
        return events

    def _award_boss_loot(self) -> list[str]:
        """Pay the boss table once, on the frame the fight is won.

        `BossFight.defeated` has a single writer, so the guard set here only has to
        stop the *payout* from repeating on later ticks.
        """
        boss = self.boss
        if boss is None or id(boss) in self._loot_awarded:
            return []
        if not self.award_loot:
            return ["boss_defeated", "boss_arena_unlocked"]
        if self.items is None or self.rng is None:
            raise ValueError(
                "boss loot cannot be awarded without items and rng; "
                "construct the sim with both or set award_loot=False"
            )
        self._loot_awarded.add(id(boss))
        drops = roll_for(self.boss_loot_table, self.rng, self.items)
        for drop in drops:
            drop.pos = boss.body.pos
        self.pickups.extend(drops)
        events = ["boss_defeated", "boss_arena_unlocked"]
        if not drops:
            events.append("boss_dropped_nothing")
        events.extend("boss_dropped_" + d.item_id for d in drops)
        return events

    def _award_enemy_loot(self, enemy: Enemy) -> list[str]:
        """Roll a dead enemy's table, once, using the shared helper."""
        if not self.award_loot:
            return []
        if self.items is None or self.rng is None:
            raise ValueError(
                "loot cannot be awarded without items and rng; "
                "construct the sim with both or set award_loot=False"
            )
        drops = award_loot_for(enemy, self.items, self.rng, self._loot_awarded)
        self.pickups.extend(drops)
        if not drops:
            return ["enemy_dropped_nothing"]
        return ["enemy_dropped_" + d.item_id for d in drops]

    def _collect_loot(self) -> list[str]:
        if self.inventory is None:
            return []
        self.pickups, events = collect_nearby(
            self.pickups, self.player.pos, self.inventory, self.blocked_pickups
        )
        return events

    def _try_dash(self, intent: Intent) -> None:
        """Start a dash if it is affordable and legal, otherwise say why.

        Three separate refusals because they need three different UI reactions:
        on cooldown (wait), out of stamina (rest) and already dashing (ignore).
        Dash is the only stamina consumer today, so the stamina bar finally has a
        gameplay reason to exist.
        """
        if self.player.is_dashing:
            self.events.append("dash_refused_already_dashing")
            return
        if not self.player.can_dash():
            self.events.append("dash_refused_cooldown")
            return
        if not self.vitals.spend_stamina(DASH_COST):
            self.events.append("dash_refused_stamina")
            return
        if not self.player.begin_dash(intent):
            # can_dash() was true a moment ago; treat a False here as a bug, not a
            # silent refund, because the stamina has already been taken.
            raise RuntimeError("begin_dash refused after can_dash() approved it")
        # Dash i-frames are a dodge window: they overwrite a shorter remaining window
        # but never a longer one, so dashing cannot cancel damage already survived.
        self.vitals.invulnerable_ticks = max(
            self.vitals.invulnerable_ticks, DASH_I_FRAMES_TICKS
        )
        self.events.append("dashed")

    def _begin_swing(self) -> None:
        """Start a melee swing, or report why it did not start.

        Refusing silently would be the worst option: the player presses attack and
        nothing happens with no feedback.
        """
        # A swing that has finished is **not** busy. Testing `self.swing is not None` alone
        # refused every attack after the first one: the object is only cleared at `reset()`,
        # and `is_finished` turns true on a later tick than the button press - `_begin_swing`
        # runs before `_advance_combat`, so the tick a swing ends in still sees the old
        # object. The player got exactly one hit per life and every later press said
        # `attack_refused_busy`, which reads as a dead button rather than a rule.
        if self.swing is not None and not self.swing.is_finished:
            self.events.append("attack_refused_busy")
            return
        if self.attack_cooldown > 0:
            self.events.append("attack_refused_cooldown")
            return
        if self.vitals.stamina < ATTACK_COST:
            self.events.append("attack_refused_stamina")
            return
        self.vitals.spend_stamina(ATTACK_COST)
        self.swing = MeleeAttack(facing=self.player.facing)
        self.events.append("attacked")

    def _advance_combat(self) -> None:
        """Tick the swing, apply its damage, then let enemies act."""
        if self.attack_cooldown > 0:
            self.attack_cooldown -= 1
        if self.swing is not None:
            was_finished = self.swing.is_finished
            self.swing.tick()
            if not was_finished and self.swing.is_finished:
                # The recovery clock starts when the swing ends, not when it starts,
                # so the real cost is swing + cooldown and chaining cannot skip it.
                self.attack_cooldown = ATTACK_COOLDOWN_TICKS
            if self.swing.is_active:
                targets = [e.body for e in self.enemies if e.body.vitals.alive]
                # The boss is **not** in `enemies`: it has its own field, because its
                # patterns and phases are a different machine from a wandering slime. That
                # split is right, but it meant a swing only ever looked at ordinary
                # creatures - the guardian could be stood next to and hit forever without
                # losing a point of health, and `v04_guardian` could never close from play.
                # Every boss test called `BossFight.apply_damage` directly, which is why
                # nothing caught it: the tests proved the boss can die, not that a player
                # can kill it.
                if self.boss is not None and self.boss.body.vitals.alive:
                    targets.append(self.boss.body)
                # `resolve_melee` applies the damage itself, so adding the body here is the
                # whole fix; a second `apply_damage` call would have hit for double.
                for hit in resolve_melee(self.swing, self.player.pos, targets):
                    self.events.append("hit_" + hit.name)

        if not self.vitals.alive:
            self.events.append("player_dead")
            return

        # Vitals must tick on every frame, not only when an enemy exists: stamina
        # regen and i-frames are player systems, and gating them on "is there a
        # monster nearby" would freeze the stamina bar in an empty room.
        self.vitals.tick(sprinting=self.player.sprinting)

        for enemy in self.enemies:
            if not enemy.body.vitals.alive:
                # A corpse killed by the player's swing still pays, exactly once.
                # The bookkeeping set is separate from `_loot_awarded` because loot
                # may be disabled entirely, and a disabled payout must still announce
                # the death exactly once instead of screaming it every tick.
                if id(enemy) not in self._death_seen:
                    self._death_seen.add(id(enemy))
                    self.events.append("enemy_died")
                    self._record_corpse(enemy)
                    self.events.extend(self._award_enemy_loot(enemy))
                continue
            enemy_events = enemy.tick(self.player.pos, self.world)
            self.events.extend(enemy_events)
            if "enemy_died" in enemy_events:
                self._death_seen.add(id(enemy))
                self._record_corpse(enemy)
                self.events.extend(self._award_enemy_loot(enemy))
            if "enemy_attack_lands" in enemy_events:
                lost = self.vitals.take_damage(enemy.profile.damage)
                self.events.extend(self.vitals.events)
                # Recorded even when i-frames refused it (lost == 0): "an attack landed
                # and cost nothing" is what i-frames *mean*, and a UI that animates a
                # blocked hit needs to know it happened.
                self.hits.append((enemy.body.name, enemy.profile.damage, lost, self.vitals.health))
                if lost > 0:
                    self.events.append("player_damaged")
                if not self.vitals.alive:
                    self.events.append("player_died")

    def _record_corpse(self, enemy) -> None:
        """Remember where an enemy fell, once.

        Guarded on `_death_seen` by every caller, so a corpse is written exactly once
        - the same discipline the death event and the loot payout already use.
        """
        self.corpses.append(
            (enemy.body.name, enemy.body.pos.x, enemy.body.pos.y, self.tick)
        )
        self.events.append("corpse_" + enemy.body.name)

    def _resolve_move(self, delta: Vec2) -> Vec2:
        """Move per axis, cancelling each axis independently on collision.

        Per-axis resolution is what makes sliding along a wall feel normal in
        top-down games and is trivial to port to ``move_and_slide`` semantics.
        """
        resolved_x: int = 0
        resolved_y: int = 0

        if delta.x != 0:
            candidate = Vec2(self.player.pos.x + delta.x, self.player.pos.y)
            if self._fits(candidate):
                resolved_x = delta.x
            else:
                self.events.append("blocked_x")

        if delta.y != 0:
            candidate = Vec2(self.player.pos.x + resolved_x, self.player.pos.y + delta.y)
            if self._fits(candidate):
                resolved_y = delta.y
            else:
                self.events.append("blocked_y")

        return Vec2(resolved_x, resolved_y)

    def _fits(self, pos: Vec2) -> bool:
        world_w, world_h = self.world.bounds_milli()
        r = self.player.radius
        if pos.x - r < 0 or pos.y - r < 0:
            return False
        if pos.x + r > world_w or pos.y + r > world_h:
            return False
        return not self.world.is_solid_at(pos, r)

    # -- observation --------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """Read-only view of the whole simulation state (C2)."""
        return {
            "tick": self.tick,
            "player": self.player.to_dict(),
            "anim": self.anim.to_dict(),
            "events": list(self.events),
            "health": self.vitals.health,
            "alive": self.vitals.alive,
            "enemies_alive": sum(1 for e in self.enemies if e.body.vitals.alive),
            "stamina": self.vitals.stamina,
            "pickups_on_ground": len(self.pickups),
            "corpses": len(self.corpses),
            "boss_defeated": bool(self.boss.defeated) if self.boss else False,
        }

    def trace_hash(self) -> str:
        """Stable hash of the state, used as the port oracle for GDScript."""
        import hashlib
        import json

        payload = json.dumps(self.snapshot(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def tile_of_player(self) -> tuple[int, int]:
        return self.world.tile_at(self.player.pos)


def world_centre_tile(world: World) -> Vec2:
    """Convenience spawn point in the middle of a world."""
    return Vec2(world.width // 2 * TILE_MILLI, world.height // 2 * TILE_MILLI)
