from __future__ import annotations

from dataclasses import dataclass

from BaseClasses import Location

from .cars import CarData
from .cups import CUP_STAGES, CupData
from .items import (
    DC_CAR_ITEMS,
    DC_TRACK_ITEMS,
    STOCK_CAR_ITEMS,
    STOCK_CUP_ITEMS,
    STOCK_TRACK_ITEMS,
    STUNT_ARENA_ID_OFFSET,
    ItemData,
)
from .stunt_arena import STOCK_STUNT_ARENA, StuntArenaData
from .tracks import TrackData

# Location IDs use the owning item's ID plus a check-specific offset.
SINGLE_RACE_ID_OFFSET = 1
PRACTICE_STAR_ID_OFFSET = 2
TIME_TRIAL_ID_OFFSET = 10
REVERSE_TIME_TRIAL_ID_OFFSET = TIME_TRIAL_ID_OFFSET + 1
MIRROR_TIME_TRIAL_ID_OFFSET = TIME_TRIAL_ID_OFFSET + 2
CHAMPIONSHIP_ID_OFFSET = 5
CUP_STAGE_ID_STEP = 10

CUP_STAGE_PLACEMENT_NAMES = {1: "1st", 2: "2nd or Higher", 3: "3rd or Higher"}


@dataclass(frozen=True)
class LocationData:
    id: int
    name: str
    event_key: str
    source: CarData | TrackData | CupData | StuntArenaData


def get_single_race_location_name(track: TrackData) -> str:
    return f"Win Single Race: {track.display_name}"

def get_practice_star_location_name(track: TrackData) -> str:
    return f"Find Practice Star: {track.display_name}"

def get_time_trial_location_name(track: TrackData) -> str:
    return f"Beat Normal Time Trial: {track.display_name}"

def get_reverse_time_trial_location_name(track: TrackData) -> str:
    return f"Beat Reverse Time Trial: {track.display_name}"

def get_mirror_time_trial_location_name(track: TrackData) -> str:
    return f"Beat Mirror Time Trial: {track.display_name}"

def get_championship_location_name(cup: CupData) -> str:
    return f"Win {cup.display_name}"

def get_cup_stage_placement_location_name(cup: CupData, stage_number: int, place: int) -> str:
    return f"Place {CUP_STAGE_PLACEMENT_NAMES[place]}: {cup.display_name} - Stage {stage_number}"

def get_stunt_arena_star_location_name(arena: StuntArenaData, star_number: int) -> str:
    return f"Find {arena.display_name} Star: {star_number}"

def get_car_race_win_location_name(car: CarData) -> str:
    return f"Win Race with Car: {car.display_name}"


def get_single_race_event_key(track: TrackData) -> str:
    return f"single_race_win:{track.folder}"

def get_practice_star_event_key(track: TrackData) -> str:
    return f"practice_star:{track.folder}"

def get_time_trial_event_key(track: TrackData) -> str:
    return f"time_trial_normal:{track.folder}"

def get_reverse_time_trial_event_key(track: TrackData) -> str:
    return f"time_trial_reverse:{track.folder}"

def get_mirror_time_trial_event_key(track: TrackData) -> str:
    return f"time_trial_mirror:{track.folder}"

def get_championship_event_key(cup: CupData) -> str:
    return f"championship_win:{cup.difficulty}"

def get_cup_stage_placement_event_key(cup: CupData, stage_number: int, place: int) -> str:
    return f"cup_stage_place:{cup.folder}:stage_{stage_number}:top_{place}"

def get_stunt_arena_star_event_key(star_number: int) -> str:
    return f"stunt_star:{star_number}"

def get_car_race_win_event_key(car: CarData) -> str:
    return f"car_race_win:{car.folder}"


def get_car_location_data(car_items: tuple[ItemData, ...]) -> tuple[LocationData, ...]:
    locations: list[LocationData] = []

    for item in car_items:
        car = item.source
        if not isinstance(car, CarData):
            raise TypeError(f"Expected a car item, got {item.name!r}.")

        locations.append(LocationData(
            item.id + SINGLE_RACE_ID_OFFSET,
            get_car_race_win_location_name(car),
            get_car_race_win_event_key(car),
            car,
        ))

    return tuple(locations)


def get_track_location_data(track_items: tuple[ItemData, ...]) -> tuple[LocationData, ...]:
    locations: list[LocationData] = []

    for item in track_items:
        track = item.source
        if not isinstance(track, TrackData):
            raise TypeError(f"Expected a track item, got {item.name!r}.")

        locations.extend((
            LocationData(
                item.id + SINGLE_RACE_ID_OFFSET,
                get_single_race_location_name(track),
                get_single_race_event_key(track),
                track,
            ),
            LocationData(
                item.id + PRACTICE_STAR_ID_OFFSET,
                get_practice_star_location_name(track),
                get_practice_star_event_key(track),
                track,
            ),
            LocationData(
                item.id + TIME_TRIAL_ID_OFFSET,
                get_time_trial_location_name(track),
                get_time_trial_event_key(track),
                track,
            ),
            LocationData(
                item.id + MIRROR_TIME_TRIAL_ID_OFFSET,
                get_mirror_time_trial_location_name(track),
                get_mirror_time_trial_event_key(track),
                track,
            ),
        ))

        # Reverse checks are only reachable when the track provides reverse data.
        if track.has_reverse:
            locations.append(LocationData(
                item.id + REVERSE_TIME_TRIAL_ID_OFFSET,
                get_reverse_time_trial_location_name(track),
                get_reverse_time_trial_event_key(track),
                track,
            ))

    return tuple(locations)


def get_cup_location_data(cup_items: tuple[ItemData, ...]) -> tuple[LocationData, ...]:
    locations: list[LocationData] = []

    for item in cup_items:
        cup = item.source
        if not isinstance(cup, CupData):
            raise TypeError(f"Expected a cup item, got {item.name!r}.")

        # The current DLL championship event identifies the cup by difficulty tier.
        locations.append(LocationData(
            item.id + CHAMPIONSHIP_ID_OFFSET,
            get_championship_location_name(cup),
            get_championship_event_key(cup),
            cup,
        ))

        for stage_number, _ in enumerate(CUP_STAGES[cup.folder], start=1):
            locations.extend(
                LocationData(
                    item.id + CUP_STAGE_ID_STEP * stage_number + place,
                    get_cup_stage_placement_location_name(cup, stage_number, place),
                    get_cup_stage_placement_event_key(cup, stage_number, place),
                    cup,
                )
                for place in CUP_STAGE_PLACEMENT_NAMES
            )

    return tuple(locations)


def get_stunt_arena_location_data(arena: StuntArenaData) -> tuple[LocationData, ...]:
    return tuple(
        LocationData(
            STUNT_ARENA_ID_OFFSET + star_number,
            get_stunt_arena_star_location_name(arena, star_number),
            get_stunt_arena_star_event_key(star_number),
            arena,
        )
        for star_number in range(1, arena.star_count + 1)
    )


STOCK_CAR_LOCATIONS = get_car_location_data(STOCK_CAR_ITEMS)
DC_CAR_LOCATIONS = get_car_location_data(DC_CAR_ITEMS)
STOCK_TRACK_LOCATIONS = get_track_location_data(STOCK_TRACK_ITEMS)
DC_TRACK_LOCATIONS = get_track_location_data(DC_TRACK_ITEMS)
STOCK_CUP_LOCATIONS = get_cup_location_data(STOCK_CUP_ITEMS)
STUNT_ARENA_LOCATIONS = get_stunt_arena_location_data(STOCK_STUNT_ARENA)

# Register every supported check here; player options only affect instantiated locations.
LOCATION_DATA: tuple[LocationData, ...] = (
    *STOCK_CAR_LOCATIONS,
    *DC_CAR_LOCATIONS,
    *STOCK_TRACK_LOCATIONS,
    *DC_TRACK_LOCATIONS,
    *STOCK_CUP_LOCATIONS,
    *STUNT_ARENA_LOCATIONS,
)

LOCATION_NAME_TO_ID = {
    location.name: location.id
    for location in LOCATION_DATA
}

EVENT_KEY_TO_LOCATION_ID = {
    location.event_key: location.id
    for location in LOCATION_DATA
}


class RVGLLocation(Location):
    game = "RVGL"
