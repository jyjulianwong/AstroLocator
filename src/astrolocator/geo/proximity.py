"""Distances from places to planetary lines, measured on the WGS84 ellipsoid.

For each (place, line) pair we find the nearest point *on the line geometry* (never a
longitude difference) and report the ellipsoidal geodesic distance to it:

1. Coarse: unit vectors on the sphere; the vertex with the largest dot product with the
   place is the nearest vertex of that part. Working in 3-D unit vectors makes the
   antimeridian and the poles non-special.
2. Fine: the nearest point on the great-circle arcs adjacent to that vertex (segments
   are at most 0.25 degrees long for horizon curves, and meridians are great circles).
3. Distance: `geographiclib` geodesic inverse problem from the place to that point, for lines
   within `EXACT_WITHIN_KM`; farther lines use the spherical distance (within 0.5%).

The sphere-nearest point can differ from the ellipsoid-nearest one only at second order,
which brute-force comparison in the tests bounds well under 0.1 km.
"""

import math
from dataclasses import dataclass

import numpy as np
from geographiclib.geodesic import Geodesic
from numpy.typing import NDArray
from pydantic import BaseModel

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.lines import PlanetaryLine

_WGS84 = Geodesic.WGS84
Array = NDArray[np.float64]

# A presentation default (not a claim about how far astrological influence reaches).
DEFAULT_PREFERRED_RANGE_KM = 300.0
# Beyond this the ellipsoidal geodesic is replaced by the spherical great-circle distance to the
# same point (within about 0.5%): a line that far away contributes under 0.05% to any score
# (exp(-2000/250)), and the geodesic solver is the one slow step.
EXACT_WITHIN_KM = 2000.0
EARTH_RADIUS_KM = 6371.0088


class Place(BaseModel):
    latitude: float
    longitude: float


class PlanetaryLineProximity(BaseModel):
    body: Body
    angle: Angle
    distance_km: float
    closest_point_latitude: float
    closest_point_longitude: float
    is_within_preferred_range: bool


def _unit_vectors(lon_deg: Array, lat_deg: Array) -> Array:
    lon, lat = np.radians(lon_deg), np.radians(lat_deg)
    return np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], axis=-1)


def _to_lat_lon(vectors: Array) -> tuple[Array, Array]:
    lat = np.degrees(np.arctan2(vectors[..., 2], np.hypot(vectors[..., 0], vectors[..., 1])))
    lon = np.degrees(np.arctan2(vectors[..., 1], vectors[..., 0]))
    return lat, lon


def _nearest_on_arc(points: Array, a: Array, b: Array) -> Array:
    """Nearest point to each row of `points` on the minor great-circle arc a-b (all unit
    vectors, one arc per row)."""
    normal = np.cross(a, b)
    norm = np.linalg.norm(normal, axis=-1, keepdims=True)
    degenerate = norm[..., 0] < 1e-15
    safe_normal = normal / np.where(norm < 1e-15, 1.0, norm)
    projected = points - np.sum(points * safe_normal, axis=-1, keepdims=True) * safe_normal
    projected_norm = np.linalg.norm(projected, axis=-1, keepdims=True)
    candidate = projected / np.where(projected_norm < 1e-15, 1.0, projected_norm)
    # The candidate lies on the arc iff it is on the b-side of a and the a-side of b.
    inside = (np.sum(np.cross(a, candidate) * safe_normal, axis=-1) >= 0) & (
        np.sum(np.cross(candidate, b) * safe_normal, axis=-1) >= 0
    )
    use_candidate = inside & ~degenerate & (projected_norm[..., 0] >= 1e-15)
    da = np.sum(points * a, axis=-1)
    db = np.sum(points * b, axis=-1)
    endpoint = np.where((da >= db)[..., None], a, b)
    return np.where(use_candidate[..., None], candidate, endpoint)


@dataclass(frozen=True)
class _Part:
    vectors: Array  # (n, 3)


class LineIndex:
    """Pre-computed vertex vectors for a chart's lines; reuse across many places."""

    def __init__(self, lines: list[PlanetaryLine]) -> None:
        self.lines = lines
        self._parts: list[list[_Part]] = []
        for line in lines:
            parts = []
            for coordinates in line.geometry.coordinates:
                arr = np.asarray(coordinates, dtype=np.float64)
                parts.append(_Part(_unit_vectors(arr[:, 0], arr[:, 1])))
            self._parts.append(parts)

    def _closest(self, places: Array, line_index: int) -> tuple[Array, Array]:
        """(unit vector of nearest point, chord dot) for each place on one line."""
        best_vectors = np.zeros_like(places)
        best_dot = np.full(len(places), -2.0)
        for part in self._parts[line_index]:
            vectors = part.vectors
            dots = places @ vectors.T  # (m, n)
            nearest = np.argmax(dots, axis=1)
            for neighbour in (-1, 0):  # arcs (i-1, i) and (i, i+1)
                start = np.clip(nearest + neighbour, 0, len(vectors) - 2)
                point = _nearest_on_arc(places, vectors[start], vectors[start + 1])
                dot = np.sum(places * point, axis=-1)
                better = dot > best_dot
                best_vectors = np.where(better[:, None], point, best_vectors)
                best_dot = np.where(better, dot, best_dot)
        return best_vectors, best_dot

    def proximities(
        self,
        places: list[Place],
        preferred_range_km: float = DEFAULT_PREFERRED_RANGE_KM,
    ) -> list[list[PlanetaryLineProximity]]:
        """For every place, one proximity per line (same order as `self.lines`)."""
        if not places:
            return []
        lats = np.array([p.latitude for p in places])
        lons = np.array([p.longitude for p in places])
        vectors = _unit_vectors(lons, lats)
        results: list[list[PlanetaryLineProximity]] = [[] for _ in places]
        for line_index, line in enumerate(self.lines):
            closest, _ = self._closest(vectors, line_index)
            near_lat, near_lon = _to_lat_lon(closest)
            angles = np.arccos(np.clip(np.sum(vectors * closest, axis=-1), -1.0, 1.0))
            spherical_km = angles * EARTH_RADIUS_KM
            for i, place in enumerate(places):
                if spherical_km[i] > EXACT_WITHIN_KM:
                    distance_km = float(spherical_km[i])
                else:
                    distance_m = _WGS84.Inverse(
                        place.latitude, place.longitude, float(near_lat[i]), float(near_lon[i])
                    )["s12"]
                    distance_km = float(distance_m) / 1000.0
                results[i].append(
                    PlanetaryLineProximity(
                        body=line.body,
                        angle=line.angle,
                        distance_km=distance_km,
                        closest_point_latitude=float(near_lat[i]),
                        closest_point_longitude=float(near_lon[i]),
                        is_within_preferred_range=distance_km <= preferred_range_km,
                    )
                )
        return results


def line_proximities(
    lines: list[PlanetaryLine],
    place: Place,
    preferred_range_km: float = DEFAULT_PREFERRED_RANGE_KM,
) -> list[PlanetaryLineProximity]:
    """Convenience for one place; build a `LineIndex` yourself to analyse many."""
    return LineIndex(lines).proximities([place], preferred_range_km)[0]


def haversine_km(a: Place, b: Place) -> float:
    """Spherical great-circle distance; for sanity checks and coarse filters only."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))
