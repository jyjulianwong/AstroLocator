"""The evidence ledger: every fact a tool returned during one turn.

The assistant may only state what is in the evidence_ledger. Each fact gets an `evidence_id`; the
guard (grounding.py) checks the reply against the evidence_ledger's ids, distances, percentiles,
lines and place names, and the citations the reply carries become the evidence chips in
the UI. The evidence_ledger is built by tools, never by the model.
"""

from dataclasses import dataclass, field

from astrolocator.astro.bodies import Angle, Body


@dataclass(frozen=True)
class Evidence:
    id: str
    label: str  # short, human-readable: "Sun midheaven, 97 km from Dar es Salaam"
    detail: str = ""  # the interpretation theme, if any


@dataclass
class EvidenceLedger:
    evidence: dict[str, Evidence] = field(default_factory=dict)
    distances_km: list[float] = field(default_factory=list)
    percentiles: set[int] = field(default_factory=set)
    lines: set[tuple[Body, Angle]] = field(default_factory=set)
    places: set[str] = field(default_factory=set)  # folded names of places tools returned
    # What specialist agents answered this turn. Unlike the calculated facts above, this is
    # free text from the web: grounding lets the reply repeat figures and places that appear
    # in it, and the answer is cited like any other evidence.
    external_text: list[str] = field(default_factory=list)

    def add(self, item: Evidence) -> str:
        self.evidence.setdefault(item.id, item)
        return item.id

    def note_distance(self, km: float) -> None:
        self.distances_km.append(km)

    def note_percentile(self, percentile: float) -> None:
        # Tools round to the same whole percentile they report (clamped to 1..99).
        self.percentiles.add(max(0, min(99, round(percentile))))

    def note_line(self, body: Body, angle: Angle) -> None:
        self.lines.add((body, angle))

    def note_place(self, folded_name: str) -> None:
        self.places.add(folded_name)

    def note_external(self, text: str) -> None:
        self.external_text.append(text)
