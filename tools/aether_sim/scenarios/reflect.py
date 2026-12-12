"""Cross-engine reflection: a production feature, usable as a test."""

from __future__ import annotations

from dataclasses import dataclass

from ..intent import Intent
from ..sim import Sim
from ..vec import Vec2


@dataclass(frozen=True, slots=True)
class ReflectResult:
    """Outcome of trying to reflect a projectile, kept for UI/telemetry."""

    direction: Vec2
    quality: str  # "clean" | "late" | "none"


def reflect(projectile_dir: Vec2, facing: Vec2, timing_error_ticks: int) -> ReflectResult:
    """Reflect a projectile when facing roughly into it within a timing window.

    Args:
        projectile_dir: direction the projectile travels.
        facing: player's facing direction.
        timing_error_ticks: how many ticks early/late the button was pressed.

    Returns:
        ReflectResult with the outgoing direction and quality. An unknown timing
        is a failure, never a silent success.
    """
    if projectile_dir.is_zero() or facing.is_zero():
        return ReflectResult(direction=Vec2(0, 0), quality="none")
    # Facing must oppose the projectile: dot product of facing and travel < 0.
    dot = facing.x * projectile_dir.x + facing.y * projectile_dir.y
    if dot >= 0:
        return ReflectResult(direction=Vec2(0, 0), quality="none")
    if timing_error_ticks < 0:
        timing_error_ticks = -timing_error_ticks
    if timing_error_ticks <= 2:
        quality = "clean"
    elif timing_error_ticks <= 6:
        quality = "late"
    else:
        return ReflectResult(direction=Vec2(0, 0), quality="none")
    return ReflectResult(direction=Vec2(-projectile_dir.x, -projectile_dir.y), quality=quality)


def scenario_smoke() -> dict[str, object]:
    """Minimal headless smoke scenario for C5."""
    sim = Sim()
    for _ in range(10):
        sim.step(Intent(move_x=1, move_y=1))
    return {"scenario": "smoke", "ticks": sim.tick, "hash": sim.trace_hash()[:16]}
