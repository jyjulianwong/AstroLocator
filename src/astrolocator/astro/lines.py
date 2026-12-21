"""Planetary-angle line geometry (MC, IC, AC, DC) from apparent RA/Dec and sidereal time.

Notation: east-positive longitude lambda, latitude phi, declination delta, right
ascension alpha, Greenwich apparent sidereal time GAST. The hour angle of a body seen
from (lambda, phi) is H = GAST + lambda - alpha. Then:

- **MC**: H = 0, so lambda = alpha - GAST: a whole meridian. **IC**: H = 180 degrees.
- **AC / DC**: the body is on the horizon, cos H = -tan(phi) tan(delta). Rather than
  sampling latitude (singular where the curve turns back at |phi| = 90 - |delta|), we
  parametrise by H in (0, 180):  phi(H) = atan(-cos H / tan delta),
  lambda = alpha - GAST -/+ H  (AC rising: H negative, so minus; DC setting: plus).
  phi is monotonic in H and the curve is smooth everywhere, so one curve per body per
  angle covers every latitude with |phi| <= 90 - |delta|. Poleward of that the body is
  circumpolar or never rises, and **no line exists**; we do not extrapolate.
- Geometric horizon (altitude 0 of the body's centre): no refraction, no semi-diameter,
  geocentric positions, and latitude is used as given (spherical-Earth approximation;
  the geodetic/geocentric difference is under 0.2 degrees).

Output is GeoJSON-shaped (RFC 7946): longitudes in [-180, 180], lines crossing the
antimeridian are split into separate parts at +/-180 rather than wrapping.
"""

import math
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.ephemeris import BodyPosition, Snapshot

Point = tuple[float, float]  # (longitude, latitude)

# Target spacing between sampled points on AC/DC curves, as a great-circle angle.
MAX_CHORD_DEG = 0.25
# Meridians (MC/IC) are straight in longitude/latitude, so a coarse step is exact.
MERIDIAN_STEP_DEG = 1.0
_INITIAL_H_INTERVALS = 72
_MAX_BISECTIONS = 16
_DEGENERATE_DECLINATION_DEG = 1e-9


class LineGeometry(BaseModel):
    type: Literal["MultiLineString"] = "MultiLineString"
    coordinates: list[list[Point]]


class PlanetaryLine(BaseModel):
    body: Body
    angle: Angle
    right_ascension_deg: float
    declination_deg: float
    # AC/DC exist only equatorward of this |latitude| (90 - |declination|); MC/IC: 90.
    max_abs_latitude_deg: float
    geometry: LineGeometry


class GeometryError(ValueError):
    """A generated line violates a geometric invariant."""


def normalise_longitude(longitude: float) -> float:
    """Maps any longitude to [-180, 180)."""
    return (longitude + 180.0) % 360.0 - 180.0


def _chord_deg(a: Point, b: Point) -> float:
    """Great-circle angle between two (lon, lat) points, in degrees."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(h))))


def meridian(longitude: float) -> list[list[Point]]:
    lon = normalise_longitude(longitude)
    steps = int(180 / MERIDIAN_STEP_DEG)
    return [[(lon, -90.0 + i * MERIDIAN_STEP_DEG) for i in range(steps + 1)]]


def _horizon_point(declination_deg: float, hour_angle_deg: float) -> float:
    """Latitude at which a body of the given declination is on the horizon at hour angle H."""
    tan_dec = math.tan(math.radians(declination_deg))
    return math.degrees(math.atan(-math.cos(math.radians(hour_angle_deg)) / tan_dec))


def horizon_curve(
    right_ascension_deg: float,
    declination_deg: float,
    gast_deg: float,
    angle: Literal[Angle.AC, Angle.DC],
) -> list[list[Point]]:
    """AC or DC curve as GeoJSON-ready parts, ordered by hour angle.

    The curve is cut exactly where it reaches +/-180 degrees of longitude (the hour
    angle of each crossing is solved, not interpolated), so every vertex lies on the
    horizon to rounding error.
    """
    sign = -1.0 if angle == Angle.AC else 1.0
    base = right_ascension_deg - gast_deg

    if abs(declination_deg) < _DEGENERATE_DECLINATION_DEG:
        # A body on the celestial equator is on the horizon at H = +/-90 for every
        # latitude: AC/DC degenerate to meridians a quarter turn from the MC.
        return meridian(base + sign * 90.0)

    def at(h: float) -> Point:
        return (base + sign * h, _horizon_point(declination_deg, h))

    # lambda = base + sign*H reaches 180 + 360 m at H = sign*(180 + 360 m - base).
    crossings = sorted(
        h for m in range(-4, 5) if 0.0 < (h := sign * (180.0 + 360.0 * m - base)) < 180.0
    )
    bounds = [0.0, *crossings, 180.0]
    parts: list[list[Point]] = []
    for h0, h1 in zip(bounds, bounds[1:], strict=False):
        if h1 - h0 < 1e-12:
            continue
        points = _refine(at, h0, h1)
        # Within one interval the unwrapped longitude stays inside one 360 window.
        offset = round((base + sign * (h0 + h1) / 2.0) / 360.0) * 360.0
        parts.append([(max(-180.0, min(180.0, lon - offset)), lat) for lon, lat in points])
    return [part for part in parts if len(part) >= 2]


def _refine(at: Callable[[float], Point], h0: float, h1: float) -> list[Point]:
    """Samples at(h) over [h0, h1], bisecting until no chord exceeds MAX_CHORD_DEG."""
    intervals = max(1, math.ceil((h1 - h0) / (180.0 / _INITIAL_H_INTERVALS)))
    hs = [h0 + (h1 - h0) * i / intervals for i in range(intervals + 1)]
    samples = [at(h) for h in hs]
    refined: list[Point] = [samples[0]]
    stack = [
        (hs[i], samples[i], hs[i + 1], samples[i + 1], 0) for i in range(intervals - 1, -1, -1)
    ]
    while stack:
        ha, pa, hb, pb, depth = stack.pop()
        if depth < _MAX_BISECTIONS and _chord_deg(_wrap(pa), _wrap(pb)) > MAX_CHORD_DEG:
            hm = (ha + hb) / 2.0
            pm = at(hm)
            stack.append((hm, pm, hb, pb, depth + 1))
            stack.append((ha, pa, hm, pm, depth + 1))
        else:
            refined.append(pb)
    return refined


def _wrap(point: Point) -> Point:
    return (normalise_longitude(point[0]), point[1])


def validate_geometry(geometry: LineGeometry) -> None:
    """Raises `GeometryError` if a line breaks range, finiteness or antimeridian rules."""
    if not geometry.coordinates:
        raise GeometryError("line has no parts")
    for part in geometry.coordinates:
        if len(part) < 2:
            raise GeometryError("line part has fewer than two points")
        for lon, lat in part:
            if not (math.isfinite(lon) and math.isfinite(lat)):
                raise GeometryError("non-finite coordinate")
            if not -180.0 <= lon <= 180.0 or not -90.0 <= lat <= 90.0:
                raise GeometryError(f"coordinate out of range: ({lon}, {lat})")
        for a, b in zip(part, part[1:], strict=False):
            if abs(a[0] - b[0]) > 180.0:
                raise GeometryError("segment jumps across the antimeridian")


def build_lines(snapshot: Snapshot) -> list[PlanetaryLine]:
    """All 40 lines (10 bodies x MC, IC, AC, DC) for one instant."""
    lines: list[PlanetaryLine] = []
    for position in snapshot.positions:
        lines.extend(_body_lines(position, snapshot.gast_deg))
    return lines


def _body_lines(position: BodyPosition, gast_deg: float) -> list[PlanetaryLine]:
    ra, dec = position.right_ascension_deg, position.declination_deg
    mc_lon = ra - gast_deg
    geometries: list[tuple[Angle, list[list[Point]]]] = [
        (Angle.MC, meridian(mc_lon)),
        (Angle.IC, meridian(mc_lon + 180.0)),
        (Angle.AC, horizon_curve(ra, dec, gast_deg, Angle.AC)),
        (Angle.DC, horizon_curve(ra, dec, gast_deg, Angle.DC)),
    ]
    result: list[PlanetaryLine] = []
    for angle, parts in geometries:
        geometry = LineGeometry(coordinates=parts)
        validate_geometry(geometry)
        horizon = angle in (Angle.AC, Angle.DC)
        result.append(
            PlanetaryLine(
                body=position.body,
                angle=angle,
                right_ascension_deg=ra,
                declination_deg=dec,
                max_abs_latitude_deg=90.0 - abs(dec) if horizon else 90.0,
                geometry=geometry,
            )
        )
    return result
