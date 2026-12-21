"""Chart assembly: one deterministic, serialisable astrocartography result.

A chart depends only on the **UTC instant** (and engine/ephemeris versions): line
positions are independent of where the person was born, so the birthplace is not part
of the chart and not part of its id. That keeps the id free of location data and lets
charts for the same instant share a cache entry.
"""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from astrolocator.astro.ephemeris import Ephemeris, EphemerisMetadata
from astrolocator.astro.lines import (
    MAX_CHORD_DEG,
    MERIDIAN_STEP_DEG,
    PlanetaryLine,
    build_lines,
)

# Bump whenever calculation output can change for the same input (new convention, new
# sampling, algorithm fix). It is part of the chart id, so caches invalidate themselves.
ENGINE_VERSION = "1.0.0"

COORDINATE_SYSTEM = (
    "GeoJSON (RFC 7946) longitude/latitude in degrees, east/north positive, spherical "
    "approximation of the horizon condition; longitudes in [-180, 180], antimeridian-split"
)
CONVENTIONS = (
    "Apparent geocentric positions of date; geometric horizon (no refraction, parallax or "
    "semi-diameter); MC/IC from hour angle 0/180; AC/DC from cos H = -tan(lat) tan(dec)"
)


class LineConfig(BaseModel):
    max_chord_deg: float = MAX_CHORD_DEG
    meridian_step_deg: float = MERIDIAN_STEP_DEG


class CalculationMetadata(BaseModel):
    engine_version: str
    ephemeris: EphemerisMetadata
    coordinate_system: str
    conventions: str
    line_config: LineConfig


class BodyPositionOut(BaseModel):
    body: str
    ecliptic_longitude_deg: float
    ecliptic_latitude_deg: float
    right_ascension_deg: float
    declination_deg: float
    distance_au: float


class Chart(BaseModel):
    chart_id: str
    utc: datetime
    julian_date_tt: float
    delta_t_seconds: float
    gast_deg: float
    metadata: CalculationMetadata
    positions: list[BodyPositionOut]
    lines: list[PlanetaryLine]


def compute_chart_id(utc: datetime, metadata: CalculationMetadata) -> str:
    """sha256 over the canonical description of everything that determines the output."""
    canonical: dict[str, Any] = {
        "utc": utc.astimezone(UTC).replace(microsecond=0).isoformat(),
        "engine_version": metadata.engine_version,
        "ephemeris": metadata.ephemeris.model_dump(mode="json"),
        "line_config": metadata.line_config.model_dump(mode="json"),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return "chart_" + hashlib.sha256(payload.encode()).hexdigest()[:32]


def compute_chart(utc: datetime, ephemeris: Ephemeris) -> Chart:
    """The astrocartography chart for one UTC instant (seconds resolution)."""
    if utc.tzinfo is None:
        raise ValueError("utc must be timezone-aware")
    utc = utc.astimezone(UTC).replace(microsecond=0)
    snapshot = ephemeris.snapshot(utc)
    metadata = CalculationMetadata(
        engine_version=ENGINE_VERSION,
        ephemeris=ephemeris.metadata(),
        coordinate_system=COORDINATE_SYSTEM,
        conventions=CONVENTIONS,
        line_config=LineConfig(),
    )
    return Chart(
        chart_id=compute_chart_id(utc, metadata),
        utc=utc,
        julian_date_tt=snapshot.julian_date_tt,
        delta_t_seconds=snapshot.delta_t_seconds,
        gast_deg=snapshot.gast_deg,
        metadata=metadata,
        positions=[
            BodyPositionOut(**p.model_dump(mode="python") | {"body": p.body.value})
            for p in snapshot.positions
        ],
        lines=build_lines(snapshot),
    )


def to_geojson(chart: Chart) -> dict[str, Any]:
    """A FeatureCollection with one MultiLineString feature per planetary line."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "body": line.body.value,
                    "angle": line.angle.value,
                    "max_abs_latitude_deg": line.max_abs_latitude_deg,
                },
                "geometry": line.geometry.model_dump(mode="json"),
            }
            for line in chart.lines
        ],
    }
