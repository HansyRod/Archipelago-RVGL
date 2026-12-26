"""Temporary progression chains used during fill, then resolved to normal unlocks."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import TYPE_CHECKING

from BaseClasses import Item, Location, MultiWorld
from Fill import FillError

from .items import RVGLItem

if TYPE_CHECKING:
    from .world import RVGLWorld


class ProgressiveChainItem(RVGLItem):
    def __init__(self, name: str, unlocks: tuple[RVGLItem, ...], player: int) -> None:
        # This code is temporary: finalize_multiworld restores the concrete items before output.
        super().__init__(name, unlocks[0].classification, unlocks[0].code, player)
        self.unlocks = unlocks


def replace_chain_items(
    world: RVGLWorld, progitempool: list[Item], replacements: Mapping[int, ProgressiveChainItem],
) -> None:
    # Use identity: copies of the same progressive item compare equal in Archipelago.
    progitempool[:] = [replacements.get(id(item), item) for item in progitempool]
    world.multiworld.itempool[:] = [
        replacements.get(id(item), item) for item in world.multiworld.itempool
    ]


def resolve_item_chains(multiworld: MultiWorld) -> None:
    """Materialize every RVGL player's chains using one snapshot of logical spheres."""
    # Track the next unlock separately for each receiving player and chain.
    next_unlock_index: Counter[tuple[int, str]] = Counter()
    replacements: dict[int, RVGLItem] = {}
    placements: list[tuple[Location, ProgressiveChainItem, RVGLItem]] = []

    # Do not change items while iterating: the sphere calculation must collect the
    # original progressive copies, including all RVGL players' chains together.
    # Visit spheres from earliest to latest.
    for sphere in multiworld.get_spheres():
        chain_locations: dict[tuple[int, str], list[Location]] = defaultdict(list)
        # Group locations by recipient and chain, starting from a deterministic order.
        for location in sorted(sphere):
            placeholder = location.item
            if isinstance(placeholder, ProgressiveChainItem):
                chain_item_name = placeholder.name
                chain_locations[placeholder.player, chain_item_name].append(location)
        # Randomize unlock assignments only within the same chain and sphere.
        for key, locations in sorted(chain_locations.items()):
            multiworld.worlds[key[0]].random.shuffle(locations)
            # Assign each copy its next unlock and record the replacement without applying it yet.
            for location in locations:
                placeholder = location.item
                assert isinstance(placeholder, ProgressiveChainItem)
                if next_unlock_index[key] >= len(placeholder.unlocks):
                    raise FillError(f"RVGL chain {placeholder} has too many placed copies.")
                item = placeholder.unlocks[next_unlock_index[key]]
                if not location.item_rule(item):
                    raise FillError(f"RVGL chain cannot place {item} at {location}.")
                next_unlock_index[key] += 1
                replacements[id(placeholder)] = item
                placements.append((location, placeholder, item))

    # Check that every placeholder is placed and each chain has its expected number of copies.
    if any(isinstance(item, ProgressiveChainItem)
           and (id(item) not in replacements or next_unlock_index[item.player, item.name] != len(item.unlocks))
           for item in multiworld.itempool):
        raise FillError("An RVGL progression chain has missing or unplaced items after fill.")

    # Apply the planned location replacements after the original sphere traversal has finished.
    for location, placeholder, item in placements:
        location.item = item
        item.location = location
        placeholder.location = None
    # Update the global item pool to match the resolved location contents.
    multiworld.itempool[:] = [
        replacements.get(id(item), item) for item in multiworld.itempool
    ]
