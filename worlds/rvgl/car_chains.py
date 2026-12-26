"""Temporary progressive car items used during fill, then resolved to normal unlocks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from BaseClasses import Item

from .cars import CarData
from .item_chains import ProgressiveChainItem, replace_chain_items
from .items import ITEM_DATA, RVGLItem

if TYPE_CHECKING:
    from .world import RVGLWorld


CAR_RATINGS = {
    item.name: item.source.rating
    for item in ITEM_DATA
    if isinstance(item.source, CarData)
}


class CarChainItem(ProgressiveChainItem):
    def __init__(self, chain_index: int, cars: tuple[RVGLItem, ...], player: int) -> None:
        super().__init__(f"Progressive Car (chain {chain_index + 1})", cars, player)
        self.chain_index = chain_index


def prepare_car_chains(world: RVGLWorld, progitempool: list[Item]) -> None:
    """Replace this player's remaining car items with seeded progressive chains."""
    if world.car_chains:
        return

    # Named placement constraints take precedence over the chain arrangement.
    restricted_items = world.options.local_items.value | world.options.non_local_items.value
    cars_by_rating: list[list[RVGLItem]] = [[] for _ in range(5)]
    for item in progitempool:
        if (item.player == world.player and item.game == world.game
                and item.name in CAR_RATINGS and item.name not in restricted_items):
            cars_by_rating[CAR_RATINGS[item.name]].append(item)

    for cars in cars_by_rating:
        # Start with a canonical order so other players' pool ordering does not affect the chains.
        cars.sort(key=lambda item: item.name)
        world.random.shuffle(cars)

    chain_count = max(len(cars_by_rating[3]), len(cars_by_rating[4]))
    world.car_chains = tuple(
        tuple(cars.pop() for cars in cars_by_rating if cars)
        for _ in range(chain_count)
    )
    replacements = {
        id(car): CarChainItem(chain_index, chain, world.player)
        for chain_index, chain in enumerate(world.car_chains)
        for car in chain
    }
    replace_chain_items(world, progitempool, replacements)
