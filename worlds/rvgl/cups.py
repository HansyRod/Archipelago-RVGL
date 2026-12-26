from dataclasses import dataclass


# Object with relevant car information
@dataclass(frozen=True)
class CupData:
    folder: str
    display_name: str
    difficulty: int

# List of the 28 original Re-Volt cars
STOCK_CUPS: tuple[CupData, ...] = (
    CupData("bronze", "Bronze Cup", 1),
    CupData("silver", "Silver Cup", 2),
    CupData("gold", "Gold Cup", 3),
    CupData("platinum", "Platinum Cup", 4),
)


# Match the PC and DC default stage layouts in the randomizer's cups.rs.
# Each stage is (track folder, laps, reverse, mirror).
CUP_STAGES = {
    "bronze": (
        ("nhood1", 3, False, False),
        ("market2", 4, False, False),
        ("muse2", 3, False, False),
        ("garden1", 5, False, False),
    ),
    "silver": (
        ("toylite", 6, False, False),
        ("nhood1", 4, False, True),
        ("wild_west1", 4, False, False),
        ("toy2", 4, False, False),
    ),
    "silver-dc": (
        ("roof", 4, False, False),
        ("toylite", 6, False, False),
        ("wild_west1", 4, False, False),
        ("toy2", 4, False, False),
    ),
    "gold": (
        ("nhood2", 5, False, False),
        ("toylite", 8, False, True),
        ("ship1", 5, False, False),
        ("muse1", 5, False, False),
    ),
    "platinum": (
        ("market1", 6, False, False),
        ("wild_west2", 6, False, False),
        ("toylite", 10, True, True),
        ("muse1", 6, False, True),
        ("ship2", 6, False, False),
    ),
}
