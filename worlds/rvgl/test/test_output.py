import json
import tempfile
import unittest
import zipfile
from copy import deepcopy
from itertools import product
from pathlib import Path
from unittest.mock import patch

from Options import PlandoItem
from test.general import setup_multiworld
from Utils import Version
from worlds.Files import container_version, is_ap_player_container

from .. import RVGLWorld
from ..cars import DC_CARS, STOCK_CARS, CarData
from ..cups import STOCK_CUPS
from ..items import (
    DC_CAR_ITEMS,
    FILLER_ITEMS,
    STOCK_CAR_ITEMS,
    STUNT_ARENA_ID_OFFSET,
    get_car_item_name,
    get_cup_item_name,
    get_track_item_name,
)
from ..locations import LOCATION_DATA, STUNT_ARENA_LOCATIONS
from ..output import build_randomizer_config
from ..stunt_arena import STOCK_STUNT_ARENA_STAR_COUNT
from ..tracks import DC_TRACKS, STOCK_TRACKS


class TestOutput(unittest.TestCase):
    def test_starting_content_repairs_are_exported_per_player(self) -> None:
        multiworld = setup_multiworld([RVGLWorld] * 3, steps=("generate_early",), seed=0, options=[
            {"starting_cars": 0, "starting_tracks": 0},
            {"starting_cars": 0, "starting_tracks": 0,
             "start_inventory": {"Car: Toyeca": 1, "Track: Ghost Town 2": 1}},
            {},
        ])
        for world, expected in zip(multiworld.worlds.values(), ((1, 1), (0, 0), (3, 1))):
            with self.subTest(player=world.player):
                # Match Main.py's timing for explicit starting inventory.
                for item_name, count in world.options.start_inventory.value.items():
                    for _ in range(count):
                        world.push_precollected(world.create_item(item_name))
                world.create_regions()
                exported = build_randomizer_config(world)["archipelago"]["yamlOptions"]
                self.assertEqual((exported["starting_cars"], exported["starting_tracks"]), expected)
                self.assertEqual(exported["start_inventory"], world.options.start_inventory.value)

    def test_capacity_repairs_are_exported_with_the_created_location_mappings(self) -> None:
        location_options = (
            "include_single_race_wins", "include_practice_stars", "include_normal_time_trials",
            "include_reverse_time_trials", "include_mirror_time_trials", "include_stunt_arena_stars",
        )
        for seed in range(8):
            with self.subTest(seed=seed):
                multiworld = setup_multiworld(RVGLWorld, seed=seed, options={
                    **dict.fromkeys(location_options, False),
                    "carsanity": "disabled", "cup_stage_placements": "disabled",
                    "include_dreamcast_cars": True, "include_dreamcast_track_rooftops": True,
                })
                world = multiworld.worlds[1]
                archipelago = build_randomizer_config(world)["archipelago"]
                for name in location_options:
                    self.assertIs(archipelago["yamlOptions"][name], bool(getattr(world.options, name)))
                self.assertEqual(archipelago["yamlOptions"]["carsanity"], world.options.carsanity.current_key)
                self.assertEqual(
                    archipelago["yamlOptions"]["cup_stage_placements"], world.options.cup_stage_placements.current_key,
                )
                self.assertIs(archipelago["carsanity"], world.is_carsanity_enabled())
                self.assertEqual(archipelago["locations"], {
                    location.event_key: location.id for location in LOCATION_DATA
                    if location.name in {check.name for check in world.get_locations() if check.address is not None}
                })
                self.assertGreaterEqual(len(archipelago["locations"]), len(world.get_remaining_item_data()))

    @patch("worlds.rvgl.output.time_ns", return_value=1_792_833_654_681_395_400)
    def test_yaml_options_include_resolved_game_and_common_settings(self, mock_time_ns) -> None:
        multiworld = setup_multiworld([RVGLWorld, RVGLWorld], seed=0, options=[
            {"logic_difficulty": "expert", "car_distribution": "shuffle", "cup_distribution": "shuffle",
             "starting_cars": 2,
             "include_dreamcast_cars": True, "include_mirror_time_trials": False,
             "accessibility": "minimal", "progression_balancing": 35},
            {"logic_difficulty": "casual", "starting_cars": 4},
        ])
        world = multiworld.worlds[1]
        car_names = [get_car_item_name(car) for car in STOCK_CARS[:2]]
        world.options.local_items.value = set(car_names)
        world.options.start_inventory.value = {car_names[0]: 2}
        world.options.item_links.value = [{"name": "Shared Cars", "item_pool": set(car_names),
                                           "replacement_item": None, "link_replacement": False}]
        world.options.plando_items.value = [PlandoItem(
            items={car_names[0]: 1}, locations=["Bronze Cup Win"], world={2, 1}, count=1,
        )]
        before = deepcopy(world.options)
        config = build_randomizer_config(world)
        exported = json.loads(json.dumps(config))["archipelago"]["yamlOptions"]
        self.assertEqual(set(exported), set(RVGLWorld.options_dataclass.type_hints))
        self.assertEqual(exported["logic_difficulty"], "expert")
        self.assertEqual(exported["car_distribution"], "shuffle")
        self.assertEqual(exported["cup_distribution"], "shuffle")
        self.assertEqual(exported["starting_cars"], 2)
        self.assertIs(exported["include_dreamcast_cars"], True)
        self.assertIs(exported["include_mirror_time_trials"], False)
        self.assertEqual(exported["carsanity"], "disabled")
        self.assertEqual(exported["accessibility"], "minimal")
        self.assertEqual(exported["progression_balancing"], 35)
        self.assertEqual(exported["local_items"], sorted(car_names))
        self.assertEqual(exported["start_inventory"], {car_names[0]: 2})
        self.assertEqual(exported["item_links"], [{"name": "Shared Cars", "item_pool": sorted(car_names),
                                                  "replacement_item": None, "link_replacement": False}])
        self.assertEqual(exported["plando_items"], [{
            "items": {car_names[0]: 1}, "locations": ["Bronze Cup Win"], "world": [1, 2],
            "from_pool": True, "force": "silent", "count": 1, "percentage": 100,
        }])
        self.assertEqual(world.options, before)
        self.assertEqual(build_randomizer_config(world), config)
        other = build_randomizer_config(multiworld.worlds[2])["archipelago"]["yamlOptions"]
        self.assertEqual(other["logic_difficulty"], "casual")
        self.assertEqual(other["starting_cars"], 4)
        self.assertEqual(other["plando_items"], [])

    def test_export_uses_manifest_world_version(self) -> None:
        multiworld = setup_multiworld(RVGLWorld, seed=0)
        world = multiworld.worlds[1]
        config = build_randomizer_config(world)
        self.assertEqual(config["archipelago"]["worldVersion"], world.manifest["world_version"])
        self.assertNotIn("schemaVersion", config["archipelago"])
        for version in (Version(0, 1, 0), Version(0, 1, 7), Version(1, 0, 0)):
            with self.subTest(version=version), patch.object(RVGLWorld, "world_version", version):
                config = build_randomizer_config(world)
                self.assertEqual(config["archipelago"]["worldVersion"], version.as_simple_string())
                self.assertEqual(config["metadata"]["version"], "0.3.0")

    def test_config_preserves_content_and_starting_unlocks(self) -> None:
        multiworld = setup_multiworld(RVGLWorld, seed=0)
        config = build_randomizer_config(multiworld.worlds[1])
        self.assertEqual(set(config), {
            "metadata", "global_options", "stockCars", "dcCars", "extraCars", "tracks", "cups", "archipelago",
        })
        self.assertEqual(config["metadata"]["seed"], multiworld.seed_name)
        self.assertEqual(config["metadata"]["version"], "0.3.0")
        self.assertRegex(config["metadata"]["profileName"], r"^ap_[0-9a-f]{12}$")
        self.assertTrue(config["global_options"]["is_stock_cars"])
        self.assertTrue(config["global_options"]["is_stock_tracks"])
        self.assertFalse(any(
            value for key, value in config["global_options"].items()
            if key not in {"is_stock_cars", "is_stock_tracks"}
        ))
        self.assertEqual(config["extraCars"], [])
        self.assertEqual([car["folder"] for car in config["stockCars"]], [car.folder for car in STOCK_CARS])
        self.assertEqual([car["folder"] for car in config["dcCars"]], [car.folder for car in DC_CARS])
        # The runtime assigns track configs by slot, rather than looking them up by folder.
        self.assertEqual([track["folder"] for track in config["tracks"]], [
            "nhood1", "market2", "muse2", "garden1", "toylite", "wild_west1",
            "toy2", "nhood2", "ship1", "muse1", "market1", "wild_west2", "ship2",
        ])

        entries = []
        for car, data in zip(config["stockCars"] + config["dcCars"], (*STOCK_CARS, *DC_CARS)):
            self.assertEqual(car["rating"], data.rating)
            self.assertTrue(car["selectable_player"] and car["selectable_cpu"])
            entries.append((car, "obtain", get_car_item_name(data), f"car:{data.folder}"))
        tracks_by_folder = {track.folder: track for track in (*STOCK_TRACKS, *DC_TRACKS)}
        for track in config["tracks"]:
            data = tracks_by_folder[track["folder"]]
            self.assertEqual(track["difficulty"], data.difficulty)
            entries.append((track, "obtain", get_track_item_name(data), f"track:{data.folder}"))
        for cup, data in zip(config["cups"], STOCK_CUPS):
            self.assertEqual((cup["name"], cup["difficulty"]), (data.display_name, data.difficulty))
            entries.append((cup, "obtainCondition", get_cup_item_name(data), f"cup:{data.difficulty}"))

        self.assertEqual(len(entries), len(STOCK_CARS) + len(DC_CARS) + len(STOCK_TRACKS) + len(STOCK_CUPS))
        for entry, obtain_key, item_name, required_item in entries:
            with self.subTest(item=item_name):
                self.assertEqual(entry[obtain_key], 13)
                self.assertEqual(entry["customUnlock"], {
                    "trackFolder": [], "requiredCount": 0, "archipelagoItem": required_item,
                })

    def test_cups_have_valid_defaults_and_stage_variants(self) -> None:
        multiworld = setup_multiworld(RVGLWorld, seed=0)
        config = build_randomizer_config(multiworld.worlds[1])
        track_folders = {track["folder"] for track in config["tracks"]}
        for cup in config["cups"]:
            with self.subTest(cup=cup["name"]):
                self.assertEqual(cup["numCars"], 8)
                self.assertEqual(cup["numTries"], 3)
                self.assertEqual(cup["perRaceRequiredPlace"], 3)
                self.assertEqual(cup["overallRequiredPlace"], 1)
                self.assertEqual(len(cup["carsPerClass"]), 6)
                self.assertEqual(sum(cup["carsPerClass"]), cup["numCars"] - 1)
                self.assertEqual(cup["pointsTable"], [10, 6, 4, 3, 2, 1] + [0] * 24)
                self.assertGreater(len(cup["stages"]), 0)
                self.assertLessEqual(len(cup["stages"]), 16)
                for stage in cup["stages"]:
                    self.assertIn(stage["trackFolder"], track_folders)
                    self.assertGreaterEqual(stage["numLaps"], 1)
                    self.assertIsInstance(stage["isReverse"], bool)
                    self.assertIsInstance(stage["isMirror"], bool)
        self.assertEqual([len(cup["stages"]) for cup in config["cups"]], [4, 4, 4, 5])
        self.assertEqual(config["cups"][2]["stages"][1], {
            "trackFolder": "toylite", "numLaps": 8, "isReverse": False, "isMirror": True,
        })
        self.assertEqual(config["cups"][3]["stages"][2], {
            "trackFolder": "toylite", "numLaps": 10, "isReverse": True, "isMirror": True,
        })

    def test_archipelago_metadata_matches_registered_ids_and_unlock_conditions(self) -> None:
        multiworld = setup_multiworld(
            [RVGLWorld, RVGLWorld], seed=0,
            options=[{"include_stunt_arena_stars": True}, {"include_stunt_arena_stars": False}],
        )
        multiworld.player_name[2] = "Player Two \u00c9"
        for player, world in multiworld.worlds.items():
            with self.subTest(player=player):
                config = build_randomizer_config(world)
                archipelago = config["archipelago"]
                self.assertEqual(set(archipelago), {
                    "worldVersion", "slotNumber", "slotName", "carsanity", "locations", "items", "goal", "goalEventKeys",
                    "yamlOptions",
                })
                self.assertEqual(archipelago["worldVersion"], world.world_version.as_simple_string())
                self.assertEqual(archipelago["slotNumber"], player)
                self.assertEqual(archipelago["slotName"], world.player_name)
                self.assertIs(archipelago["carsanity"], False)
                self.assertEqual(archipelago["goal"], "platinum_cup")
                self.assertEqual(archipelago["goalEventKeys"], ["championship_win:4"])
                self.assertIn("championship_win:4", archipelago["locations"])
                self.assertNotIn("goalEventKey", archipelago)
                self.assertEqual(
                    {key: value for key, value in archipelago["items"].items() if key.startswith("filler:")},
                    {f"filler:{item.name}": item.id for item in FILLER_ITEMS},
                )

                stunt_locations = {
                    event_key: location_id
                    for event_key, location_id in archipelago["locations"].items()
                    if event_key.startswith("stunt_star:")
                }
                if world.options.include_stunt_arena_stars:
                    self.assertEqual(stunt_locations, {
                        f"stunt_star:{number}": STUNT_ARENA_ID_OFFSET + number
                        for number in range(1, STOCK_STUNT_ARENA_STAR_COUNT + 1)
                    })
                else:
                    self.assertEqual(stunt_locations, {})

                active_locations = {
                    location.name: location.id
                    for location in LOCATION_DATA
                    if location.source not in DC_TRACKS
                    and not isinstance(location.source, CarData)
                    and (location not in STUNT_ARENA_LOCATIONS or world.options.include_stunt_arena_stars)
                    and not location.event_key.startswith("cup_stage_place:")
                }
                for mapping, registered_ids in (
                    (archipelago["items"], world.item_name_to_id),
                    (archipelago["locations"], active_locations),
                ):
                    self.assertEqual(len(mapping), len(registered_ids))
                    self.assertEqual(set(mapping.values()), set(registered_ids.values()))
                    self.assertTrue(all(isinstance(key, str) for key in mapping))
                    self.assertTrue(all(type(value) is int for value in mapping.values()))
                for location in LOCATION_DATA:
                    if location.name in active_locations:
                        self.assertEqual(archipelago["locations"][location.event_key], location.id)
                    else:
                        self.assertNotIn(location.event_key, archipelago["locations"])

                for entry in config["stockCars"] + config["dcCars"] + config["tracks"] + config["cups"]:
                    if "customUnlock" in entry:
                        self.assertIn(entry["customUnlock"]["archipelagoItem"], archipelago["items"])

                # Precollected unlocks must remain in the ID map for initial server delivery.
                starting_ids = {item.code for item in multiworld.precollected_items[player]}
                self.assertTrue(starting_ids.issubset(archipelago["items"].values()))
                self.assertNotIn("Victory", archipelago["items"])
                self.assertNotIn("Victory", archipelago["locations"])
                self.assertEqual(json.loads(json.dumps(archipelago)), archipelago)

    def test_track_check_options_filter_each_players_output(self) -> None:
        location_options = {
            "include_single_race_wins": "single_race_win:",
            "include_practice_stars": "practice_star:",
            "include_normal_time_trials": "time_trial_normal:",
            "include_reverse_time_trials": "time_trial_reverse:",
            "include_mirror_time_trials": "time_trial_mirror:",
        }
        for option, prefix in location_options.items():
            with self.subTest(option=option):
                multiworld = setup_multiworld(
                    [RVGLWorld, RVGLWorld], seed=0,
                    options=[{option: False, "carsanity": "enabled"}, {option: True, "carsanity": "enabled"}],
                )
                for player, world in multiworld.worlds.items():
                    with self.subTest(player=player):
                        mappings = build_randomizer_config(world)["archipelago"]["locations"]
                        expected_mappings = {
                            location.event_key: location.id for location in LOCATION_DATA
                            if location not in STUNT_ARENA_LOCATIONS
                            and location.source not in DC_CARS
                            and location.source not in DC_TRACKS
                            and not location.event_key.startswith("cup_stage_place:")
                            and (getattr(world.options, option) or not location.event_key.startswith(prefix))
                        }
                        self.assertEqual(mappings, expected_mappings)

    def test_cup_stage_placement_ids_with_both_silver_cup_variants(self) -> None:
        placements_by_mode = {"disabled": (), "first_place_only": (1,), "top_3_only": (3,), "all": (1, 2, 3)}
        options = [
            {"cup_stage_placements": mode, "include_dreamcast_track_rooftops": rooftops}
            for mode, rooftops in product(placements_by_mode, (False, True))
        ]
        multiworld = setup_multiworld([RVGLWorld] * len(options), seed=0, options=options)
        for player, world in multiworld.worlds.items():
            mode = options[player - 1]["cup_stage_placements"]
            with self.subTest(player=player, mode=mode):
                expected = {
                    f"cup_stage_place:{cup}:stage_{stage}:top_{place}": 3_000_000 + 100 * index + 10 * stage + place
                    for index, (cup, count) in enumerate((("bronze", 4), ("silver", 4), ("gold", 4), ("platinum", 5)))
                    for stage in range(1, count + 1)
                    for place in placements_by_mode[mode]
                }
                archipelago = build_randomizer_config(world)["archipelago"]
                self.assertEqual(archipelago["yamlOptions"]["cup_stage_placements"], mode)
                self.assertEqual({
                    key: value for key, value in archipelago["locations"].items() if key.startswith("cup_stage_place:")
                }, expected)
                self.assertEqual(archipelago["goalEventKeys"], ["championship_win:4"])
                self.assertEqual(len(world.get_locations()) - 1, len(archipelago["locations"]))
                self.assertEqual(len(set(archipelago["locations"].values())), len(archipelago["locations"]))

    def test_dreamcast_options_update_track_slots_and_silver_cup(self) -> None:
        # Keep expected layouts independent of CUP_STAGES to catch incorrect definitions.
        expected_stages = {
            False: [
                ("toylite", 6, False, False),
                ("nhood1", 4, False, True),
                ("wild_west1", 4, False, False),
                ("toy2", 4, False, False),
            ],
            True: [
                ("roof", 4, False, False),
                ("toylite", 6, False, False),
                ("wild_west1", 4, False, False),
                ("toy2", 4, False, False),
            ],
        }
        options = [
            {"include_dreamcast_cars": cars, "include_dreamcast_track_rooftops": rooftops}
            for cars, rooftops in product((False, True), repeat=2)
        ]
        multiworld = setup_multiworld([RVGLWorld] * len(options), seed=0, options=options)
        for player, world in multiworld.worlds.items():
            with self.subTest(player=player, options=options[player - 1]):
                config = build_randomizer_config(world)
                self.assertEqual(config["global_options"]["is_stock_cars"], not world.options.include_dreamcast_cars)
                self.assertEqual(config["global_options"]["is_stock_tracks"], not world.options.include_dreamcast_track_rooftops)
                expected_tracks = [track.folder for track in STOCK_TRACKS]
                if world.options.include_dreamcast_track_rooftops:
                    expected_tracks.insert(4, "roof")
                self.assertEqual([track["folder"] for track in config["tracks"]], expected_tracks)
                self.assertEqual([
                    (stage["trackFolder"], stage["numLaps"], stage["isReverse"], stage["isMirror"])
                    for stage in config["cups"][1]["stages"]
                ], expected_stages[bool(world.options.include_dreamcast_track_rooftops)])
                self.assertEqual(
                    {key: value for key, value in config["archipelago"]["locations"].items() if key.endswith(":roof")},
                    {location.event_key: location.id for location in LOCATION_DATA if location.source in DC_TRACKS}
                    if world.options.include_dreamcast_track_rooftops else {},
                )
                self.assertEqual([car["folder"] for car in config["dcCars"]], [car.folder for car in DC_CARS])
                for car, data in zip(config["dcCars"], DC_CARS):
                    self.assertEqual(car["obtain"], 13)
                    self.assertEqual(car["customUnlock"]["archipelagoItem"], f"car:{data.folder}")

    def test_carsanity_output_matches_each_players_car_pool_and_track_check_options(self) -> None:
        options = [
            {"carsanity": carsanity, "include_dreamcast_cars": cars, "include_single_race_wins": race_wins,
             "starting_tracks": 1}
            for carsanity, cars, race_wins in product(("disabled", "enabled"), (False, True), (False, True))
        ]
        multiworld = setup_multiworld([RVGLWorld] * len(options), seed=0, options=options)
        for player, world in multiworld.worlds.items():
            with self.subTest(player=player, options=options[player - 1]):
                config = json.loads(json.dumps(build_randomizer_config(world)))
                archipelago = config["archipelago"]
                enabled = options[player - 1]["carsanity"] == "enabled"
                dreamcast = options[player - 1]["include_dreamcast_cars"]
                self.assertIs(archipelago["carsanity"], enabled)
                car_items = (*STOCK_CAR_ITEMS, *DC_CAR_ITEMS) if dreamcast else STOCK_CAR_ITEMS
                expected_car_checks = {
                    f"car_race_win:{item.source.folder}": item.id + 1 for item in car_items
                } if enabled else {}
                car_checks = {key: value for key, value in archipelago["locations"].items()
                              if key.startswith("car_race_win:")}
                self.assertEqual(car_checks, expected_car_checks)
                self.assertEqual(len(car_checks), (42 if dreamcast else 28) if enabled else 0)
                self.assertEqual(set(archipelago["locations"].values()),
                                 {location.address for location in world.get_locations() if location.address is not None})
                self.assertEqual(archipelago["slotNumber"], player)
                self.assertEqual(archipelago["goal"], "platinum_cup")
                self.assertEqual(archipelago["goalEventKeys"], ["championship_win:4"])
                self.assertNotIn("Victory", archipelago["locations"])
                race_checks = [key for key in archipelago["locations"] if key.startswith("single_race_win:")]
                self.assertEqual(len(race_checks), 13 if options[player - 1]["include_single_race_wins"] else 0)
                starting_names = {item.name for item in multiworld.precollected_items[player]}
                for item in car_items:
                    if enabled and item.name in starting_names:
                        self.assertIn(f"car_race_win:{item.source.folder}", car_checks)

    def test_goal_metadata_matches_each_players_required_checks(self) -> None:
        options = [
            {"goal": goal, "include_dreamcast_cars": cars, "include_dreamcast_track_rooftops": rooftops,
             "carsanity": carsanity, "include_single_race_wins": goal not in ("tracksanity", "tracksanity_plus"),
             "include_practice_stars": goal != "tracksanity_plus", "include_normal_time_trials": goal != "tracksanity_plus",
             "include_stunt_arena_stars": True}
            for goal, cars, rooftops, carsanity in product(
                ("platinum_cup", "carsanity", "tracksanity", "tracksanity_plus", "all_cups"),
                (False, True), (False, True), ("disabled", "enabled"),
            )
        ]
        multiworld = setup_multiworld([RVGLWorld] * len(options), seed=0, options=options)
        for player, world in multiworld.worlds.items():
            settings = options[player - 1]
            with self.subTest(player=player, options=settings):
                archipelago = json.loads(json.dumps(build_randomizer_config(world)))["archipelago"]
                if settings["goal"] == "platinum_cup":
                    expected_keys = ["championship_win:4"]
                elif settings["goal"] == "all_cups":
                    expected_keys = [
                        "championship_win:1", "championship_win:2", "championship_win:3", "championship_win:4",
                    ]
                elif settings["goal"] == "carsanity":
                    cars = (*STOCK_CARS, *DC_CARS) if settings["include_dreamcast_cars"] else STOCK_CARS
                    expected_keys = [f"car_race_win:{car.folder}" for car in cars]
                else:
                    tracks = (*STOCK_TRACKS, *DC_TRACKS) if settings["include_dreamcast_track_rooftops"] else STOCK_TRACKS
                    event_types = ["single_race_win"]
                    if settings["goal"] == "tracksanity_plus":
                        event_types += ["practice_star", "time_trial_normal"]
                    expected_keys = [f"{event_type}:{track.folder}" for track in tracks for event_type in event_types]
                expected_goal_data = {"goal": settings["goal"], "goalEventKeys": expected_keys}
                self.assertEqual({key: archipelago[key] for key in expected_goal_data}, expected_goal_data)
                self.assertEqual(archipelago["worldVersion"], world.world_version.as_simple_string())
                self.assertNotIn("goalEventKey", archipelago)
                self.assertIs(archipelago["carsanity"], settings["carsanity"] == "enabled" or settings["goal"] == "carsanity")
                for name, value in settings.items():
                    self.assertEqual(archipelago["yamlOptions"][name], value)
                active_ids = {location.address for location in world.get_locations() if location.address is not None}
                for event_key in expected_keys:
                    location_id = archipelago["locations"][event_key]
                    self.assertGreater(location_id, 0, event_key)
                    self.assertIn(location_id, active_ids, event_key)
                self.assertEqual(world.options.carsanity.current_key, settings["carsanity"])

    @patch("worlds.rvgl.output.time_ns", return_value=1_792_833_654_681_395_400)
    def test_output_is_reproducible_and_scoped_to_each_player(self, mock_time_ns) -> None:
        multiworld = setup_multiworld(
            [RVGLWorld] * 4, seed=0,
            options=[{"goal": "platinum_cup"}, {"goal": "carsanity", "include_dreamcast_cars": True},
                     {"goal": "tracksanity", "include_dreamcast_track_rooftops": True}, {"goal": "tracksanity_plus"}],
        )
        multiworld.worlds[1].push_precollected(multiworld.worlds[1].create_item("Silver Cup"))
        profiles = set()
        with tempfile.TemporaryDirectory() as directory:
            for player, world in multiworld.worlds.items():
                random_state = world.random.getstate()
                world.generate_output(directory)
                path = Path(directory) / (multiworld.get_out_file_name_base(player) + ".aprvgl")
                filename = multiworld.get_out_file_name_base(player) + ".rvgl.json"
                self.assertTrue(is_ap_player_container(world.game, path.read_bytes(), player))
                self.assertFalse(is_ap_player_container(world.game, path.read_bytes(), player + 1))
                with zipfile.ZipFile(path) as output_file:
                    self.assertEqual(set(output_file.namelist()), {"archipelago.json", filename})
                    manifest = output_file.read("archipelago.json")
                    self.assertEqual(json.loads(manifest), {
                        "compatible_version": 5,
                        "version": container_version,
                        "server": "",
                        "player": player,
                        "player_name": world.player_name,
                        "game": "RVGL",
                        "patch_file_ending": ".aprvgl",
                    })
                    contents = output_file.read(filename)
                config = json.loads(contents)
                self.assertEqual(config["metadata"]["generatedAt"], "2026-10-24T09:20:54.681395400+00:00")
                self.assertEqual(config, build_randomizer_config(world))
                self.assertEqual(config["archipelago"]["goal"], world.options.goal.current_key)
                self.assertEqual(config["archipelago"]["goalEventKeys"], list(world.get_goal_event_keys()))
                self.assertEqual(config["cups"][1]["obtainCondition"], 13)
                profiles.add(config["metadata"]["profileName"])
                world.generate_output(directory)
                with zipfile.ZipFile(path) as output_file:
                    self.assertEqual(output_file.read(filename), contents)
                    self.assertEqual(output_file.read("archipelago.json"), manifest)
                self.assertEqual(world.random.getstate(), random_state)
            self.assertEqual(len(list(Path(directory).glob("*.aprvgl"))), len(multiworld.player_ids))
            self.assertFalse(list(Path(directory).glob("*.rvgl.json")))
        self.assertEqual(len(profiles), len(multiworld.player_ids))
