from pathlib import Path

from tools.aether_sim.content import ItemDatabase

_ITEMS = ItemDatabase.load(Path(__file__).resolve().parent.parent / "data" / "items" / "items_core.json")


def with_loot(sim):
    """Give a test sim the item table and bag its enemies need to pay out.

    Killing an enemy now awards loot, and the sim refuses to kill silently without
    a table - which is exactly the guard that stopped the loot module from being
    unreachable. Tests that only care about the fight still have to say where the
    loot goes.
    """
    import random

    from tools.aether_sim.inventory import Inventory

    sim.items = _ITEMS
    sim.rng = random.Random(0)
    sim.inventory = Inventory(items=_ITEMS, capacity=12)
    return sim
