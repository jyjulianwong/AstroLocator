"""Process-wide services, built lazily once per Lambda container (or dev server)."""

from dataclasses import dataclass
from functools import lru_cache

from astrolocator.astro.ephemeris import SkyfieldEphemeris
from astrolocator.common.settings import get_settings
from astrolocator.geo.cities import CityDirectory, load_cities
from astrolocator.geo.geocode import Geocoder
from astrolocator.recommend.engine import RecommendationEngine
from astrolocator.recommend.framework import Framework, load_framework


@dataclass(frozen=True)
class Services:
    ephemeris: SkyfieldEphemeris
    directory: CityDirectory
    framework: Framework
    engine: RecommendationEngine
    geocoder: Geocoder


@lru_cache(maxsize=1)
def get_services() -> Services:
    ephemeris = SkyfieldEphemeris()
    directory = load_cities()
    framework = load_framework()
    return Services(
        ephemeris=ephemeris,
        directory=directory,
        framework=framework,
        engine=RecommendationEngine(framework, directory, ephemeris),
        geocoder=Geocoder(base_url=get_settings().geocoding_base_url),
    )
