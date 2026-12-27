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

from astrolocator.agents.astro_guide_agent.evidence_ledger import EvidenceLedger
from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.cities import CityDirectory, fold

# One bracket may hold several ids ("[ev:a, ev:b]"): models do that even when told not to.
_CITATION = re.compile(r"\[(ev:[^\]]+)\]")
_SEPARATORS = re.compile(r"[,;\s]+")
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


# A refusal ("I can't guarantee...", "this isn't a probability of success") names the very
# words a promise would use. A promise word is only a violation when nothing in the same
# sentence, shortly before it, negates it.
_NEGATION = re.compile(
    r"\b(?:can['’]?t|cannot|won['’]?t|will not|don['’]?t|doesn['’]?t|isn['’]?t|aren['’]?t|"
    r"not|no|never|nor|unable|nothing|without|neither)\b",
    re.IGNORECASE,
)
_NEGATION_WINDOW = 60


def _negated(text: str, start: int) -> bool:
    before = text[max(0, start - _NEGATION_WINDOW) : start]
    sentence = re.split(r"[.!?\n]", before)[-1]
    return bool(_NEGATION.search(sentence))


def _ids(group: str) -> list[str]:
    return [part for part in _SEPARATORS.split(group.strip()) if part]


def _numbers(pattern: re.Pattern[str], text: str) -> list[float]:
    return [float(m.group(1).replace(",", "")) for m in pattern.finditer(text)]


def check_reply(
    reply: str,
    evidence_ledger: EvidenceLedger,
    directory: CityDirectory,
    allowed_context: str = "",
) -> list[Violation]:
    """`allowed_context`: the user's message and earlier turns, whose numbers and names the
    reply may repeat without a tool call. A specialist's answer this turn counts as context too."""
    allowed_context = "\n".join([allowed_context, *evidence_ledger.external_text])
    violations: list[Violation] = []

    for group in _CITATION.findall(reply):
        for evidence_id in _ids(group):
            if evidence_id not in evidence_ledger.evidence:
                violations.append(
                    Violation("unknown citation", f"[{evidence_id}] was not returned by a tool")
                )

    stripped = _CITATION.sub("", reply)
    context_km = _numbers(_KM, allowed_context)
    for km in _numbers(_KM, stripped):
        known = evidence_ledger.distances_km + context_km
        if not any(abs(km - d) <= max(1.0, 0.01 * d) for d in known):
            violations.append(
                Violation("unsupported distance", f"{km:g} km matches no tool result")
            )

    context_pct = _numbers(_PERCENT, allowed_context)
    for pct in _numbers(_PERCENT, stripped):
        if not (
            any(abs(pct - p) <= 1 for p in evidence_ledger.percentiles)
            or any(abs(pct - p) <= 1 for p in context_pct)
        ):
            violations.append(
                Violation("unsupported percentage", f"{pct:g}% matches no tool result")
            )

    for match in _LINE.finditer(stripped):
        line = (Body(match.group(1).lower()), _ANGLE_WORDS[match.group(2).lower()])
        if line not in evidence_ledger.lines:
            violations.append(
                Violation("unreturned line", f"{match.group(0)} was not in any tool result")
            )

    haystack = _words(stripped)
    context_haystack = _words(allowed_context)
    for city in directory.cities:
        name = _words(city.name)
        if (
            name in haystack
            and fold(city.name) not in evidence_ledger.places
            and name not in context_haystack
        ):
            violations.append(
                Violation("unreturned place", f"{city.name} was not in any tool result")
            )

    for match in _PROMISE.finditer(stripped):
        if _negated(stripped, match.start()):
            continue
        violations.append(
            Violation("promise", f"'{match.group(0)}' overstates what a chart can say")
        )

    # De-duplicate, keep order.
    return list(dict.fromkeys(violations))


def number_citations(
    reply: str, evidence_ledger: EvidenceLedger
) -> tuple[str, list[tuple[int, str]]]:
    """Replaces `[ev:id]` (or `[ev:a, ev:b]`) with `[n]` markers in order of first use; returns
    the ids by number."""
    order: dict[str, int] = {}

    def swap(match: re.Match[str]) -> str:
        numbers = [
            order.setdefault(evidence_id, len(order) + 1)
            for evidence_id in _ids(match.group(1))
            if evidence_id in evidence_ledger.evidence
        ]
        return "".join(f"[{n}]" for n in dict.fromkeys(numbers))

    text = _CITATION.sub(swap, reply)
    text = re.sub(r"\s+([.,;:])", r"\1", text)
    return text, [(n, evidence_id) for evidence_id, n in order.items()]


def strip_citations(text: str) -> str:
    """Display markers ([3]) and raw citations out of text fed back to the model."""
    return re.sub(r"\s*\[(?:ev:[^\]]+|\d{1,2})\]", "", text)
