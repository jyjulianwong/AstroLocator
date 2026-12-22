# Data attribution

- `cities.csv`: derived from [GeoNames](https://www.geonames.org/) `cities15000`,
  licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Built by
  `scripts/build_cities.py`.
- `ephemeris/de440s.bsp`: JPL Development Ephemeris DE440 (short), NASA/JPL, public domain.
  Fetched by `scripts/fetch_ephemeris.py`.
- Place search for arbitrary locations uses the [Open-Meteo Geocoding API](https://open-meteo.com/en/docs/geocoding-api)
  (built on GeoNames; CC BY 4.0).
- IP-to-country lookup uses the database bundled with [geoip2fast](https://github.com/rabuchaim/geoip2fast).
  It includes GeoLite2 data created by MaxMind, available from
  [maxmind.com](https://www.maxmind.com).
