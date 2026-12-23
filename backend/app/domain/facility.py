"""Facility, area, and meter register for the simulated East Campus."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Meter:
    id: str
    name: str
    area: str
    kind: str  # main | submeter
    parent_id: str | None
    description: str


@dataclass(frozen=True)
class Facility:
    code: str
    name: str
    campus: str
    timezone: str
    interval_minutes: int
    utility_schedule: str
    meters: tuple[Meter, ...]

    def meter(self, meter_id: str) -> Meter:
        for item in self.meters:
            if item.id == meter_id:
                return item
        raise KeyError(meter_id)

    def submeters(self) -> tuple[Meter, ...]:
        return tuple(m for m in self.meters if m.kind == "submeter")

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["meters"] = [asdict(m) for m in self.meters]
        payload["simulated"] = True
        return payload


METERS: tuple[Meter, ...] = (
    Meter(
        id="MTR-MAIN",
        name="Facility main",
        area="Campus",
        kind="main",
        parent_id=None,
        description="Utility billing meter. Equals the sum of submeters plus a documented 1.5% distribution loss.",
    ),
    Meter(
        id="MTR-PROD",
        name="Production hall",
        area="Production",
        kind="submeter",
        parent_id="MTR-MAIN",
        description="Machining, assembly, and process conveyors.",
    ),
    Meter(
        id="MTR-HVAC",
        name="HVAC plant",
        area="HVAC",
        kind="submeter",
        parent_id="MTR-MAIN",
        description="Air handlers, chillers, and heating water pumps.",
    ),
    Meter(
        id="MTR-AIR",
        name="Compressed air",
        area="Compressed air",
        kind="submeter",
        parent_id="MTR-MAIN",
        description="Rotary screw compressors and dryers. Idle leak load is part of the simulated baseload.",
    ),
    Meter(
        id="MTR-OVEN",
        name="Process ovens",
        area="Process ovens",
        kind="submeter",
        parent_id="MTR-MAIN",
        description="Batch cure ovens with a weekday preheat block.",
    ),
    Meter(
        id="MTR-LIGHT",
        name="Lighting and offices",
        area="Lighting",
        kind="submeter",
        parent_id="MTR-MAIN",
        description="High-bay lighting, offices, and plug loads.",
    ),
)

FACILITY = Facility(
    code="NLC-EAST",
    name="Northline Components — East Campus",
    campus="East Campus, Building C and process annex",
    timezone="America/Chicago",
    interval_minutes=15,
    utility_schedule="NL-TOU-D3",
    meters=METERS,
)

# Documented idle targets used later by recommendations. These are modeling
# assumptions for the simulated campus, not measured utility data.
IDLE_TARGETS_KW = {
    "MTR-PROD": 40.0,
    "MTR-HVAC": 55.0,
    "MTR-AIR": 22.0,
    "MTR-OVEN": 8.0,
    "MTR-LIGHT": 12.0,
}

DISTRIBUTION_LOSS_FACTOR = 1.015
