from __future__ import annotations

import logging

from BaseClasses import CollectionState, Item, ItemClassification, Location, MultiWorld
from Options import OptionError
from worlds.AutoWorld import World

from . import car_chains, cup_chains, item_chains, items, locations, output, regions, rules, web_world
from .cars import DC_CARS, STOCK_CARS, CarData
from .cups import STOCK_CUPS
from .options import CarDistribution, CupDistribution, CupStagePlacements, Goal, LogicDifficulty, RVGLOptions
from .stunt_arena import STOCK_STUNT_ARENA
from .tracks import DC_TRACKS, STOCK_TRACKS, TrackData

_ITEM_DATA_BY_NAME = {
    item.name: item
    for item in items.ITEM_DATA
}

_LOCATION_DATA_BY_EVENT_KEY = {
    location.event_key: location
    for location in locations.LOCATION_DATA
}


class RVGLWorld(World):
    """
    Archipelago world for RVGL, a community-made OpenGL port of the RC car racing game Re-Volt.
    Control and race toy RC cars in everyday scenarios like a neighbourhood, supermarkets and gardens!
    """
    game = "RVGL"

    web = web_world.RVGLWebWorld()

    options_dataclass = RVGLOptions
    options: RVGLOptions

    item_name_to_id = items.ITEM_NAME_TO_ID
    location_name_to_id = locations.LOCATION_NAME_TO_ID

    goal_cup = next(cup for cup in STOCK_CUPS if cup.folder == "platinum")
    car_chains: tuple[tuple[items.RVGLItem, ...], ...] = ()

    def generate_early(self) -> None:
        """Grant the initial cars, tracks, and cup using this world's seeded random generator."""
        # Archipelago applies start_inventory after generate_early(), so count
        # its configured cars here rather than relying on precollected items yet.
        starting_car_count = self.options.starting_cars.value + sum(
            self.options.start_inventory.value.get(items.get_car_item_name(car), 0)
            for car in self.get_enabled_cars()
        )
        if starting_car_count == 0:
            self.options.starting_cars.value = 1
        starting_track_count = self.options.starting_tracks.value + sum(
            self.options.start_inventory.value.get(items.get_track_item_name(track), 0)
            for track in self.get_enabled_tracks()
        )
        if starting_track_count == 0:
            self.options.starting_tracks.value = 1
        rookie_cars = tuple(car for car in self.get_enabled_cars() if car.rating == 0)
        starting_cars = []
        if self.options.logic_difficulty == LogicDifficulty.option_casual:
            casual_cars = tuple(car for car in rookie_cars if car.folder in ("rc", "moss", "beatall", "tc6", "bigvolt"))
            has_other_starting_car = any(
                self.options.start_inventory.value.get(items.get_car_item_name(car), 0) > 0
                for car in casual_cars
            )
            if not has_other_starting_car:
                # Choose a qualifying car first when start_inventory does not provide one.
                starting_cars.append(self.random.choice(casual_cars))
        rookie_cars = tuple(car for car in rookie_cars if car not in starting_cars)
        starting_cars.extend(self.random.sample(
            rookie_cars, max(0, self.options.starting_cars.value - len(starting_cars)),
        ))
        easy_tracks = tuple(track for track in self.get_enabled_tracks() if track.difficulty == 1)
        bronze_cup = next(cup for cup in STOCK_CUPS if cup.folder == "bronze")

        starting_item_names = [
            *(items.get_car_item_name(car) for car in starting_cars),
            *(items.get_track_item_name(track)
              for track in self.random.sample(easy_tracks, self.options.starting_tracks.value)),
            items.get_cup_item_name(bronze_cup),
        ]

        for item_name in starting_item_names:
            self.push_precollected(self.create_item(item_name))

    def create_regions(self) -> None:
        self._ensure_location_capacity()
        regions.create_regions(self)

    def _ensure_location_capacity(self) -> None:
        """Enable additional check categories, in priority order, until all unlocks fit."""
        item_count = len(self.get_remaining_item_data())
        location_count = len(self.get_enabled_location_data())
        initial_location_count = location_count
        enabled_options = []
        priority_groups = (
            {
                "include_single_race_wins": self.is_single_race_wins_enabled(),
                "include_practice_stars": self.is_practice_stars_enabled(),
                "include_normal_time_trials": self.is_normal_time_trials_enabled(),
            },
            {
                "include_reverse_time_trials": bool(self.options.include_reverse_time_trials),
                "include_mirror_time_trials": bool(self.options.include_mirror_time_trials),
                "include_stunt_arena_stars": bool(self.options.include_stunt_arena_stars),
                "cup_stage_placements": bool(self.options.cup_stage_placements),
                "carsanity": self.is_carsanity_enabled(),
            },
        )
        for priority_group in priority_groups:
            disabled_options = [name for name, enabled in priority_group.items() if not enabled]
            while location_count < item_count and disabled_options:
                option_name = self.random.choice(disabled_options)
                disabled_options.remove(option_name)
                if option_name == "cup_stage_placements":
                    self.options.cup_stage_placements.value = CupStagePlacements.option_all
                else:
                    getattr(self.options, option_name).value = 1
                enabled_options.append(option_name)
                location_count = len(self.get_enabled_location_data())

        if location_count < item_count:
            raise OptionError(
                f"RVGL player {self.player} ({self.player_name}) has {item_count} unlock items "
                f"but only {location_count} locations after enabling all Location Pool Options."
            )
        if enabled_options:
            logging.warning(
                "RVGL player %s (%s) had %s unlock items but only %s enabled locations "
                "(%s more locations needed). Automatically enabled %s; now has %s locations.",
                self.player, self.player_name, item_count, initial_location_count,
                item_count - initial_location_count, ", ".join(enabled_options), location_count,
            )

    def set_rules(self) -> None:
        rules.set_rules(self)

    def create_items(self) -> None:
        """Create each remaining unlock once and fill the unused reward slots with filler."""
        itempool = [
            self.create_item(item.name)
            for item in self.get_remaining_item_data()
        ]

        location_count = len(self.multiworld.get_unfilled_locations(self.player))
        if len(itempool) > location_count:
            raise OptionError(
                f"RVGL player {self.player} ({self.player_name}) has {len(itempool)} unlock items "
                f"but only {location_count} enabled locations "
                f"({len(itempool) - location_count} more locations needed). "
                "Enable more Location Pool Options to increase the number of locations, "
                "or increase the starting inventory to decrease the number of required items."
            )

        itempool.extend(self.create_filler() for _ in range(location_count - len(itempool)))
        self.multiworld.itempool.extend(itempool)

    def fill_hook(
        self,
        progitempool: list[Item],
        usefulitempool: list[Item],
        filleritempool: list[Item],
        fill_locations: list[Location],
    ) -> None:
        if self.options.car_distribution == CarDistribution.option_progressive:
            car_chains.prepare_car_chains(self, progitempool)
        if self.options.cup_distribution == CupDistribution.option_progressive:
            cup_chains.prepare_cup_chain(self, progitempool)

    def collect_item(self, state: CollectionState, item: Item, remove: bool = False) -> str | None:
        if isinstance(item, item_chains.ProgressiveChainItem):
            if remove:
                # Remove the last unlock this simulated inventory owns.
                for unlock in reversed(item.unlocks):
                    if state.has(unlock.name, self.player):
                        return unlock.name
            else:
                # Grant the first unlock this simulated inventory does not own yet.
                for unlock in item.unlocks:
                    if not state.has(unlock.name, self.player):
                        return unlock.name
            return None
        return super().collect_item(state, item, remove)

    @classmethod
    def stage_finalize_multiworld(cls, multiworld: MultiWorld) -> None:
        if any(isinstance(item, item_chains.ProgressiveChainItem) for item in multiworld.itempool):
            item_chains.resolve_item_chains(multiworld)

    def get_enabled_item_data(self) -> tuple[items.ItemData, ...]:
        """Return the item definitions enabled by this player's item-pool options."""
        enabled_cars = self.get_enabled_cars()
        enabled_tracks = self.get_enabled_tracks()
        return tuple(
            item for item in items.ITEM_DATA
            if (item.source in enabled_cars
                or item.source in enabled_tracks
                or item.source in STOCK_CUPS
                or item.classification == ItemClassification.filler)
        )

    def get_remaining_item_data(self) -> tuple[items.ItemData, ...]:
        """Return uncollected unlock definitions; use after starting inventory has been applied."""
        starting_item_names = {item.name for item in self.multiworld.precollected_items[self.player]}
        return tuple(
            item for item in self.get_enabled_item_data()
            if item.classification != ItemClassification.filler and item.name not in starting_item_names
        )

    def get_enabled_location_data(self) -> tuple[locations.LocationData, ...]:
        """Return network check definitions in catalogue order without creating regions or events."""
        enabled_sources = (*self.get_enabled_cars(), *self.get_enabled_tracks(), *STOCK_CUPS, STOCK_STUNT_ARENA)
        enabled_location_types = {
            "car_race_win": self.is_carsanity_enabled(),
            "single_race_win": self.is_single_race_wins_enabled(),
            "practice_star": self.is_practice_stars_enabled(),
            "time_trial_normal": self.is_normal_time_trials_enabled(),
            "time_trial_reverse": self.options.include_reverse_time_trials,
            "time_trial_mirror": self.options.include_mirror_time_trials,
            "championship_win": True,
            "stunt_star": self.options.include_stunt_arena_stars,
        }
        cup_stage_placement_suffixes = {
            CupStagePlacements.option_disabled: (),
            CupStagePlacements.option_first_place_only: (":top_1",),
            CupStagePlacements.option_top_3_only: (":top_3",),
            CupStagePlacements.option_all: (":top_1", ":top_2", ":top_3"),
        }[self.options.cup_stage_placements.value]

        enabled_locations = []
        for location in locations.LOCATION_DATA:
            if location.source not in enabled_sources:
                continue

            # The first part of the event key identifies the location type.
            location_type = location.event_key.partition(":")[0]
            if location_type == "cup_stage_place":
                enabled = location.event_key.endswith(cup_stage_placement_suffixes)
            else:
                enabled = enabled_location_types[location_type]

            if enabled:
                enabled_locations.append(location)

        return tuple(enabled_locations)

    def get_enabled_cars(self) -> tuple[CarData, ...]:
        """Return the cars enabled by this player's item-pool options."""
        return (*STOCK_CARS, *DC_CARS) if self.options.include_dreamcast_cars else STOCK_CARS

    def get_enabled_tracks(self) -> tuple[TrackData, ...]:
        """Return the tracks enabled by this player's item-pool options."""
        return (*STOCK_TRACKS, *DC_TRACKS) if self.options.include_dreamcast_track_rooftops else STOCK_TRACKS

    def is_carsanity_enabled(self) -> bool:
        """Include car-win checks when requested by the location option or the goal."""
        return bool(self.options.carsanity) or self.options.goal == Goal.option_carsanity

    def is_single_race_wins_enabled(self) -> bool:
        """Include track-win checks when requested by the location option or the goal."""
        return bool(self.options.include_single_race_wins) or self.options.goal in (
            Goal.option_tracksanity, Goal.option_tracksanity_plus,
        )

    def is_practice_stars_enabled(self) -> bool:
        """Include Practice star checks when requested by the location option or the goal."""
        return bool(self.options.include_practice_stars) or self.options.goal == Goal.option_tracksanity_plus

    def is_normal_time_trials_enabled(self) -> bool:
        """Include Normal Time Trial checks when requested by the location option or the goal."""
        return bool(self.options.include_normal_time_trials) or self.options.goal == Goal.option_tracksanity_plus

    def get_goal_event_keys(self) -> tuple[str, ...]:
        """Return every required win key in catalogue order; all keys must be completed."""
        if self.options.goal == Goal.option_platinum_cup:
            return (locations.get_championship_event_key(self.goal_cup),)
        if self.options.goal == Goal.option_all_cups:
            return tuple(locations.get_championship_event_key(cup) for cup in STOCK_CUPS)
        if self.options.goal == Goal.option_carsanity:
            return tuple(locations.get_car_race_win_event_key(car) for car in self.get_enabled_cars())
        if self.options.goal == Goal.option_tracksanity:
            return tuple(locations.get_single_race_event_key(track) for track in self.get_enabled_tracks())
        if self.options.goal == Goal.option_tracksanity_plus:
            return tuple(
                event_key
                for track in self.get_enabled_tracks()
                for event_key in (
                    locations.get_single_race_event_key(track),
                    locations.get_practice_star_event_key(track),
                    locations.get_time_trial_event_key(track),
                )
            )
        raise ValueError(f"Unsupported RVGL goal: {self.options.goal.value}.")

    def get_goal_location_data(self) -> tuple[locations.LocationData, ...]:
        """Return the registered location definitions for all required goal checks."""
        return tuple(_LOCATION_DATA_BY_EVENT_KEY[event_key] for event_key in self.get_goal_event_keys())

    def create_item(self, name: str) -> items.RVGLItem:
        try:
            item_data = _ITEM_DATA_BY_NAME[name]
        except KeyError:
            raise ValueError(f"Unknown RVGL item: {name!r}.") from None

        return items.RVGLItem(item_data.name, item_data.classification, item_data.id, self.player)

    def get_filler_item_name(self) -> str:
        return self.random.choice(items.FILLER_ITEMS).name

    def generate_output(self, output_directory: str) -> None:
        output.generate_output(self, output_directory)
