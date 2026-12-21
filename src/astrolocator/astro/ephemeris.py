"""Ephemeris abstraction and the default Skyfield / JPL DE440s implementation.

Conventions (recorded in every chart's metadata):

- Positions are **apparent geocentric** (light-time, gravitational deflection and stellar
  aberration applied), referred to the **true equator and equinox of date** (precession
  and nutation applied). That is the frame in which Greenwich *apparent* sidereal time
  and hour angles are defined, so MC/IC/AC/DC longitudes follow directly.
- Right ascension and declination come from the real position, so a body's ecliptic
  latitude is respected (planets are not projected onto the ecliptic).
- Geocentric, not topocentric, and no atmospheric refraction: the astrocartography
  convention. The Moon's parallax (up to about 1 degree) is therefore ignored.
- Mars through Pluto use the system *barycenters* in DE440s (planet centres are not in
  that kernel); the offset from the planet's centre is a few arcseconds at most.
- Time: from 1972 the civil time is UTC (leap seconds from Skyfield's bundled table, so
  UT1 is within 0.9 s). Before 1972 UTC did not yet exist in its modern form: civil time
  was mean solar time, so the instant is taken as **UT1** and TT comes from Skyfield's
  Delta-T model. Treating pre-1972 datetimes as UTC would put sidereal time about 44 s
  (0.18 degrees of longitude) off in 1900, as comparison with Horizons showed.
- Delta-T is predicted beyond the present; charts for future dates lose accuracy, which
  is irrelevant to birth charts (birth dates cannot be in the future).
"""

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel
from skyfield.api import Loader
from skyfield.jpllib import SpiceKernel
from skyfield.timelib import Time

from astrolocator.astro.bodies import Body

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "ephemeris"
SKYFIELD_KERNEL = "de440s.bsp"

# DE440s coverage; charts outside it are rejected rather than extrapolated.
SUPPORTED_FROM = datetime(1849, 12, 27, tzinfo=UTC)
SUPPORTED_TO = datetime(2150, 1, 21, tzinfo=UTC)
UTC_ERA_START = datetime(1972, 1, 1, tzinfo=UTC)

_TARGETS = {
    Body.SUN: "sun",
    Body.MOON: "moon",
    Body.MERCURY: "mercury",
    Body.VENUS: "venus",
    Body.MARS: "mars barycenter",
    Body.JUPITER: "jupiter barycenter",
    Body.SATURN: "saturn barycenter",
    Body.URANUS: "uranus barycenter",
    Body.NEPTUNE: "neptune barycenter",
    Body.PLUTO: "pluto barycenter",
}


class EphemerisRangeError(ValueError):
    """The requested instant is outside the ephemeris coverage."""


class BodyPosition(BaseModel):
    body: Body
    ecliptic_longitude_deg: float  # true ecliptic of date, [0, 360)
    ecliptic_latitude_deg: float
    right_ascension_deg: float  # apparent, true equator/equinox of date, [0, 360)
    declination_deg: float
    distance_au: float


class EphemerisMetadata(BaseModel):
    name: str
    library: str
    library_version: str
    kernel: str
    kernel_sha256: str
    position_type: str
    frame: str
    time_scales: str


class Snapshot(BaseModel):
    """Everything about one instant that line geometry needs."""

    utc: datetime
    julian_date_tt: float
    delta_t_seconds: float
    gast_deg: float  # Greenwich apparent sidereal time, [0, 360)
    positions: list[BodyPosition]


class Ephemeris(Protocol):
    """Anything that can produce a `Snapshot`; lets another engine be swapped in."""

    def snapshot(self, utc: datetime) -> Snapshot: ...

    def metadata(self) -> EphemerisMetadata: ...


@lru_cache(maxsize=1)
def _load(directory: Path) -> tuple[Loader, SpiceKernel]:
    loader = Loader(str(directory))
    return loader, loader(SKYFIELD_KERNEL)


class SkyfieldEphemeris:
    def __init__(self, directory: Path = DATA_DIR) -> None:
        self._directory = directory
        self._loader, self._kernel = _load(directory)
        # builtin=True: the leap-second/Delta-T tables shipped with the library, so a
        # chart never depends on a network download and is reproducible per version.
        self._ts = self._loader.timescale(builtin=True)

    def _time(self, utc: datetime) -> Time:
        if utc.tzinfo is None:
            raise ValueError("utc must be timezone-aware")
        if not SUPPORTED_FROM <= utc <= SUPPORTED_TO:
            raise EphemerisRangeError(
                f"{utc.isoformat()} is outside the supported range "
                f"{SUPPORTED_FROM.date()} to {SUPPORTED_TO.date()}."
            )
        utc = utc.astimezone(UTC)
        if utc < UTC_ERA_START:
            return self._ts.ut1_jd(utc.timestamp() / 86400.0 + 2440587.5)
        return self._ts.from_datetime(utc)

    def snapshot(self, utc: datetime) -> Snapshot:
        t = self._time(utc)
        earth = self._kernel["earth"]
        positions: list[BodyPosition] = []
        for body, target in _TARGETS.items():
            apparent = earth.at(t).observe(self._kernel[target]).apparent()
            ra, dec, distance = apparent.radec(epoch="date")
            lat, lon, _ = apparent.ecliptic_latlon(epoch="date")
            positions.append(
                BodyPosition(
                    body=body,
                    ecliptic_longitude_deg=float(lon.degrees) % 360.0,
                    ecliptic_latitude_deg=float(lat.degrees),
                    right_ascension_deg=float(ra.hours) * 15.0 % 360.0,
                    declination_deg=float(dec.degrees),
                    distance_au=float(distance.au),
                )
            )
        return Snapshot(
            utc=utc.astimezone(UTC),
            julian_date_tt=float(t.tt),
            delta_t_seconds=float(t.delta_t),
            gast_deg=float(t.gast) * 15.0 % 360.0,
            positions=positions,
        )

    def metadata(self) -> EphemerisMetadata:
        from importlib.metadata import version

        sha_file = self._directory / f"{SKYFIELD_KERNEL}.sha256"
        return EphemerisMetadata(
            name="skyfield_de440s",
            library="skyfield",
            library_version=version("skyfield"),
            kernel=SKYFIELD_KERNEL,
            kernel_sha256=sha_file.read_text().strip(),
            position_type="apparent geocentric (light-time, deflection, aberration)",
            frame="true equator and equinox of date (precession and nutation applied)",
            time_scales="1972+: UTC via builtin leap seconds; before 1972: civil time taken as UT1; TT via Delta-T model",
        )
