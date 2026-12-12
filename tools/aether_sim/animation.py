"""Animation state as data, so it can be tested without a renderer (C2).

The presentation layer's only job here is to draw what the simulation says:
which clip to play and which frame. Keeping the decision in the simulation means
"did the walk animation start?" is a test, not a screenshot.
"""

from __future__ import annotations

from dataclasses import dataclass

from .vec import Vec2

#: Sprite sheets are authored 4 directions x N frames, 16x24 px cells.
DIRECTIONS: tuple[str, ...] = ("down", "left", "right", "up")

#: Clip name -> frames per second. Idle clips hold one frame.
CLIPS: dict[str, float] = {
    "idle_down": 1.0,
    "idle_left": 1.0,
    "idle_right": 1.0,
    "idle_up": 1.0,
    "walk_down": 8.0,
    "walk_left": 8.0,
    "walk_right": 8.0,
    "walk_up": 8.0,
}


class AnimationError(ValueError):
    """Raised when an unknown clip is requested."""


def direction_from_facing(facing: Vec2) -> str:
    """Pick a sprite row from the facing vector.

    Horizontal facing wins on diagonals: walking straight down-right should look
    like walking right, not flicker between rows.
    """
    if facing.is_zero():
        return "down"
    if facing.x != 0 and abs(facing.x) >= abs(facing.y):
        return "right" if facing.x > 0 else "left"
    return "down" if facing.y > 0 else "up"


@dataclass(slots=True)
class AnimState:
    """Current clip and frame clock. Frame counting is tick-based (C0)."""

    clip: str = "idle_down"
    frame: int = 0
    _accumulator: float = 0.0

    def play(self, clip: str) -> None:
        if clip not in CLIPS:
            raise AnimationError(f"unknown clip {clip!r}")
        if clip != self.clip:
            self.clip = clip
            self.frame = 0
            self._accumulator = 0.0

    def update(self, dt: float, moving: bool, facing: Vec2) -> None:
        """Advance the clock and choose idle/walk for the current direction."""
        if dt <= 0.0:
            raise AnimationError("dt must be positive; animation never uses frame count")
        prefix = "walk" if moving else "idle"
        self.play(f"{prefix}_{direction_from_facing(facing)}")

        fps = CLIPS[self.clip]
        frame_count = 1 if prefix == "idle" else 4
        self._accumulator += dt
        frame_duration = 1.0 / fps
        while self._accumulator >= frame_duration:
            self._accumulator -= frame_duration
            self.frame = (self.frame + 1) % frame_count

    def to_dict(self) -> dict[str, object]:
        return {"clip": self.clip, "frame": self.frame}
