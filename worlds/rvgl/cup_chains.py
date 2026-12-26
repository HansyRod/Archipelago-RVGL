"""Prepare the progressive chain for cup unlocks that remain in fill."""

from __future__ import annotations

from typing import TYPE_CHECKING

from BaseClasses import Item

from .cups import STOCK_CUPS
from .item_chains import ProgressiveChainItem, replace_chain_items
from .items import RVGLItem, get_cup_item_name

if TYPE_CHECKING:
    from .world import RVGLWorld


CUP_CHAIN_ORDER = tuple(get_cup_item_name(cup) for cup in STOCK_CUPS if cup.folder != "bronze")


def prepare_cup_chain(world: RVGLWorld, progitempool: list[Item]) -> None:
    # Named placement constraints take precedence, as with progressive cars.
    restricted_items = world.options.local_items.value | world.options.non_local_items.value
    available_cups = {
        item.name: item for item in progitempool
        if isinstance(item, RVGLItem) and item.player == world.player
        and item.name in CUP_CHAIN_ORDER and item.name not in restricted_items
    }
    cups = tuple(available_cups[name] for name in CUP_CHAIN_ORDER if name in available_cups)
    if len(cups) > 1:
        replace_chain_items(world, progitempool, {
            id(cup): ProgressiveChainItem("Progressive Cup", cups, world.player) for cup in cups
        })
