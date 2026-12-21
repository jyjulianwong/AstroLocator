"""Downloads JPL's DE440s ephemeris into the package data directory and verifies it.

    uv run python scripts/fetch_ephemeris.py

The file (~32 MB, public domain, valid 1849-12-26 to 2150-01-22) is git-ignored; its
SHA-256 is committed next to it (`de440s.bsp.sha256`) and recorded in every chart's
calculation metadata. Run with --update-hash to (re)write the committed hash after a
deliberate ephemeris change.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440s.bsp"
DEST_DIR = Path(__file__).resolve().parent.parent / "src/astrolocator/data/ephemeris"
BSP = DEST_DIR / "de440s.bsp"
HASH_FILE = DEST_DIR / "de440s.bsp.sha256"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    update_hash = "--update-hash" in sys.argv
    DEST_DIR.mkdir(parents=True, exist_ok=True)
    if not BSP.exists():
        print(f"downloading {URL}")
        tmp = BSP.with_suffix(".part")
        urllib.request.urlretrieve(URL, tmp)  # noqa: S310 - fixed https URL
        tmp.rename(BSP)
    actual = sha256(BSP)
    if update_hash:
        HASH_FILE.write_text(actual + "\n")
        print(f"wrote {HASH_FILE.name}: {actual}")
        return 0
    expected = HASH_FILE.read_text().strip()
    if actual != expected:
        print(f"SHA-256 mismatch for {BSP.name}: expected {expected}, got {actual}")
        return 1
    print(f"{BSP.name} OK ({actual[:12]}…)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
