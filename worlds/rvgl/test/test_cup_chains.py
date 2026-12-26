import unittest
from collections import Counter
from unittest.mock import patch

from Fill import balance_multiworld_progression, distribute_items_restrictive
from test.general import setup_multiworld
from worlds.AutoWorld import call_all
from worlds.generic.Rules import locality_rules

from .. import RVGLWorld
from ..car_chains import CarChainItem
from ..item_chains import ProgressiveChainItem
from ..options import CupDistribution, option_groups


CUP_NAMES = ("Silver Cup", "Gold Cup", "Platinum Cup")


class TestCupChains(unittest.TestCase):
    def test_cup_distribution_defaults_and_labels(self) -> None:
        multiworld = setup_multiworld(RVGLWorld, steps=(), seed=0)
        self.assertEqual(multiworld.worlds[1].options.cup_distribution, CupDistribution.option_progressive)
        self.assertEqual(CupDistribution.options, {"progressive": 0, "shuffle": 1})
        self.assertEqual(CupDistribution.from_any("progressive").current_option_name, "Progressive")
        self.assertEqual(CupDistribution.from_any("shuffle").current_option_name, "Shuffle")
        logic_group = next(group for group in option_groups if group.name == "Logic Options")
        self.assertIn(CupDistribution, logic_group.options)

    def test_progressive_cups_resolve_in_order_alongside_car_chains(self) -> None:
        multiworld = setup_multiworld([RVGLWorld] * 4, seed=0, options=[
            {},
            {"car_distribution": "shuffle", "cup_stage_placements": "all"},
            {"cup_distribution": "shuffle"},
            {"car_distribution": "shuffle", "cup_distribution": "shuffle"},
        ])
        original_pool = Counter((item.player, item.name, item.code) for item in multiworld.itempool)
        distribute_items_restrictive(multiworld)
        for player in multiworld.player_ids:
            self.assertIn("Bronze Cup", {item.name for item in multiworld.precollected_items[player]})
        cup_chains = [item for item in multiworld.itempool
                      if isinstance(item, ProgressiveChainItem) and not isinstance(item, CarChainItem)]
        self.assertEqual(Counter(item.player for item in cup_chains), {1: 3, 2: 3})
        self.assertTrue(all(tuple(unlock.name for unlock in item.unlocks) == CUP_NAMES for item in cup_chains))
        call_all(multiworld, "post_fill")
        balance_multiworld_progression(multiworld)
        before = list(multiworld.get_spheres())
        call_all(multiworld, "finalize_multiworld")
        after = list(multiworld.get_spheres())
        self.assertEqual(after, before)
        self.assertFalse(any(isinstance(item, ProgressiveChainItem) for item in multiworld.get_items()))
        self.assertEqual(Counter((item.player, item.name, item.code) for item in multiworld.itempool), original_pool)
        cup_spheres = {(location.item.player, location.item.name): sphere_index
                       for sphere_index, sphere in enumerate(after) for location in sphere
                       if location.item.name in CUP_NAMES}
        for player in (1, 2):
            sphere_indices = [cup_spheres[player, name] for name in CUP_NAMES]
            self.assertEqual(sphere_indices, sorted(sphere_indices))
        self.assertTrue(multiworld.can_beat_game())
        self.assertTrue(multiworld.fulfills_accessibility())

    def test_shuffle_matches_normal_named_cup_placement(self) -> None:
        baseline = setup_multiworld([RVGLWorld] * 2, seed=1)
        shuffled = setup_multiworld([RVGLWorld] * 2, seed=1, options={"cup_distribution": "shuffle"})
        with patch("worlds.rvgl.cup_chains.prepare_cup_chain"):
            distribute_items_restrictive(baseline)
        distribute_items_restrictive(shuffled)
        for multiworld in (baseline, shuffled):
            call_all(multiworld, "post_fill")
            balance_multiworld_progression(multiworld)
            call_all(multiworld, "finalize_multiworld")
        self.assertEqual(
            {(location.player, location.name): (location.item.player, location.item.name)
             for location in baseline.get_filled_locations()},
            {(location.player, location.name): (location.item.player, location.item.name)
             for location in shuffled.get_filled_locations()},
        )

    def test_starting_and_constrained_cups_keep_their_named_placement(self) -> None:
        multiworld = setup_multiworld([RVGLWorld] * 2, steps=("generate_early",), seed=0, options=[
            {"start_inventory": {"Gold Cup": 1}}, {"non_local_items": {"Platinum Cup"}},
        ])
        starting_cup = multiworld.worlds[1].create_item("Gold Cup")
        multiworld.worlds[1].push_precollected(starting_cup)
        for step in ("create_regions", "create_items", "set_rules"):
            call_all(multiworld, step)
        locality_rules(multiworld)

        multiworld.early_items[2]["Silver Cup"] = 1
        distribute_items_restrictive(multiworld)
        self.assertIn(starting_cup, multiworld.precollected_items[1])
        self.assertFalse(any(item.name == "Gold Cup" and item.player == 1 for item in multiworld.itempool))
        cup_chains = [item for item in multiworld.itempool if item.name == "Progressive Cup"]
        self.assertEqual(len(cup_chains), 2)
        self.assertTrue(all(item.player == 1 for item in cup_chains))
        self.assertEqual(tuple(unlock.name for unlock in cup_chains[0].unlocks), ("Silver Cup", "Platinum Cup"))
        early_location = multiworld.find_item("Silver Cup", 2)
        self.assertTrue(early_location.can_reach(multiworld.state))
        call_all(multiworld, "post_fill")
        balance_multiworld_progression(multiworld)
        call_all(multiworld, "finalize_multiworld")
        self.assertIs(multiworld.find_item("Silver Cup", 2), early_location)
        self.assertEqual(multiworld.find_item("Platinum Cup", 2).player, 1)
        self.assertTrue(multiworld.can_beat_game())
        self.assertTrue(multiworld.fulfills_accessibility())
