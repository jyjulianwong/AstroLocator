# AstroLocator

Deterministic astrocartography with an AI interpreter. Design: [docs/PHASE-0-DESIGN.md](docs/PHASE-0-DESIGN.md).

```
uv sync --all-extras
uv run --all-extras pytest
pre-commit install
uv run python scripts/fetch_ephemeris.py   # downloads the 32 MB JPL kernel
uv run uvicorn astrolocator.server.app:app --reload   # local API on :8000
```

## License

MIT. See [LICENSE](LICENSE).
