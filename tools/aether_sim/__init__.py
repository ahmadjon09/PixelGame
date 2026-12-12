"""Engine-independent AETHERFALL simulation (verification twin).

This package implements the gameplay rules that will be ported to GDScript.
It never imports pygame, never reads the clock, and never touches the network.
"""

from .sim import WORLD, Sim
from .intent import Intent
from .vec import Vec2

__all__ = ["Sim", "Intent", "Vec2", "WORLD"]
