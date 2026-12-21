"""Deterministic checks that a reply says nothing the calculation didn't produce.

Prompts alone don't stop a model inventing a distance or a city, so every reply is checked
against the turn's evidence ledger before it reaches the user:

- every citation `[ev:...]` names real evidence;
- every distance ("97 km") matches a distance a tool returned (or one the user said);
- every percentage matches a reported percentile (or one the user said);
- every planetary line mentioned ("Saturn midheaven") was returned by a tool;
- every reference city named was returned by a tool (or already in the conversation);
- no promises: guarantees, probabilities of success, "proven".

A failed check triggers one retry with the violations quoted; a second failure falls back to
a plain statement of the evidence. Citations are then numbered for display.
"""

import re
from dataclasses import dataclass

from astrolocator.agent.ledger import EvidenceLedger
from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.cities import CityDirectory, fold

_CITATION = re.compile(r"\[(ev:[^\]\s]+)\]")
_KM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:km|kilomet(?:re|er)s?)\b", re.IGNORECASE)
_PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
_BODIES = "|".join(b.value for b in Body)
_ANGLE_WORDS = {
    "lower midheaven": Angle.IC,
    "imum coeli": Angle.IC,
    "midheaven": Angle.MC,
    "ascendant": Angle.AC,
    "rising": Angle.AC,
    "descendant": Angle.DC,
    "setting": Angle.DC,
    "mc": Angle.MC,
    "ic": Angle.IC,
    "ac": Angle.AC,
    "dc": Angle.DC,
}
_ANGLE_PATTERN = "|".join(sorted(map(re.escape, _ANGLE_WORDS), key=len, reverse=True))
_LINE = re.compile(rf"\b({_BODIES})(?:'s)?\s+(?:line\s+)?({_ANGLE_PATTERN})\b", re.IGNORECASE)
_PROMISE = re.compile(
    r"\b(guarantee[ds]?|will definitely|will certainly|is certain to|proven|scientifically proven|"
    r"probability of|chance of (?:success|finding|meeting)|100% (?:sure|certain))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Violation:
    kind: str
    detail: str

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail}"


def _words(text: str) -> str:
    """Folded words padded with spaces, so " london " matches "London?" but not "Londonderry"."""
    return " " + " ".join(re.findall(r"[a-z0-9]+", fold(text))) + " "


def _numbers(pattern: re.Pattern[str], text: str) -> list[float]:
    return [float(m.group(1).replace(",", "")) for m in pattern.finditer(text)]


def check_reply(
    reply: str,
    ledger: EvidenceLedger,
    directory: CityDirectory,
    allowed_context: str = "",
) -> list[Violation]:
    """`allowed_context`: the user's message and earlier turns, whose numbers and names the
    reply may repeat without a tool call."""
    violations: list[Violation] = []

    for evidence_id in _CITATION.findall(reply):
        if evidence_id not in ledger.evidence:
            violations.append(
                Violation("unknown citation", f"[ev:{evidence_id}] was not returned by a tool")
            )

    stripped = _CITATION.sub("", reply)
    context_km = _numbers(_KM, allowed_context)
    for km in _numbers(_KM, stripped):
        known = ledger.distances_km + context_km
        if not any(abs(km - d) <= max(1.0, 0.01 * d) for d in known):
            violations.append(
                Violation("unsupported distance", f"{km:g} km matches no tool result")
            )

    context_pct = _numbers(_PERCENT, allowed_context)
    for pct in _numbers(_PERCENT, stripped):
        if not (
            any(abs(pct - p) <= 1 for p in ledger.percentiles)
            or any(abs(pct - p) <= 1 for p in context_pct)
        ):
            violations.append(
                Violation("unsupported percentage", f"{pct:g}% matches no tool result")
            )

    for match in _LINE.finditer(stripped):
        line = (Body(match.group(1).lower()), _ANGLE_WORDS[match.group(2).lower()])
        if line not in ledger.lines:
            violations.append(
                Violation("unreturned line", f"{match.group(0)} was not in any tool result")
            )

    haystack = _words(stripped)
    context_haystack = _words(allowed_context)
    for city in directory.cities:
        name = _words(city.name)
        if (
            name in haystack
            and fold(city.name) not in ledger.places
            and name not in context_haystack
        ):
            violations.append(
                Violation("unreturned place", f"{city.name} was not in any tool result")
            )

    for match in _PROMISE.finditer(stripped):
        violations.append(
            Violation("promise", f"'{match.group(0)}' overstates what a chart can say")
        )

    # De-duplicate, keep order.
    return list(dict.fromkeys(violations))


def number_citations(reply: str, ledger: EvidenceLedger) -> tuple[str, list[tuple[int, str]]]:
    """Replaces `[ev:id]` with `[n]` in order of first use; returns the ids by number."""
    order: dict[str, int] = {}

    def swap(match: re.Match[str]) -> str:
        evidence_id = match.group(1)
        if evidence_id not in ledger.evidence:
            return ""
        number = order.setdefault(evidence_id, len(order) + 1)
        return f"[{number}]"

    text = _CITATION.sub(swap, reply)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    return text, [(n, evidence_id) for evidence_id, n in order.items()]


def strip_citations(text: str) -> str:
    """Display markers ([3]) and raw citations out of text fed back to the model."""
    return re.sub(r"\s*\[(?:ev:[^\]\s]+|\d{1,2})\]", "", text)
