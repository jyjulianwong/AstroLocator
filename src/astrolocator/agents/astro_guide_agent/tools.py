"""The assistant's tools: thin, read-only wrappers over the deterministic engine.

Every tool returns plain data with `evidence_id`s and records what it returned in the turn's
evidence ledger (evidence_ledger.py), which is what the grounding guard later checks the reply
against.
Tools take flat, simple parameters (ADK passes their schema straight to the model) and
return `{"error": ...}` rather than raising, so the model can tell the person what went wrong.

Birth data never appears in a tool's arguments or results: the chart lives in the context.
"""

from collections.abc import Callable
from typing import Any

from astrolocator.agents.astro_guide_agent import a2ui_messages
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.evidence_ledger import Evidence
from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.cities import fold
from astrolocator.geo.geocode import GeocodingError
from astrolocator.geo.proximity import PlanetaryLineProximity
from astrolocator.recommend.engine import (
    PlaceAnalysis,
    PlaceRef,
    RankedCity,
    city_ref,
    custom_place_ref,
)
from astrolocator.recommend.framework import Valence
from astrolocator.recommend.scoring import Contribution

_BODY_NAMES = {b.value: b.value.capitalize() for b in Body}
_ANGLE_NAMES = {
    Angle.MC: "midheaven",
    Angle.IC: "lower midheaven",
    Angle.AC: "rising",
    Angle.DC: "setting",
}
_ANGLE_MEANING = {
    Angle.MC: "highest point overhead; traditionally linked to career and public life",
    Angle.IC: "lowest point underfoot; traditionally linked to home and roots",
    Angle.AC: "rising on the eastern horizon; traditionally linked to identity",
    Angle.DC: "setting on the western horizon; traditionally linked to partnerships",
}
_ANGLE_INPUT = {
    "mc": Angle.MC, "midheaven": Angle.MC, "ic": Angle.IC, "lower midheaven": Angle.IC,
    "imum coeli": Angle.IC, "ac": Angle.AC, "ascendant": Angle.AC, "rising": Angle.AC,
    "dc": Angle.DC, "descendant": Angle.DC, "setting": Angle.DC,
}  # fmt: skip
SUMMARY_LIMIT = 5
MAX_PLACES = 4


def line_label(body: Body, angle: Angle) -> str:
    return f"{_BODY_NAMES[body.value]} {_ANGLE_NAMES[angle]}"


def _km(value: float) -> float:
    return round(value, 1) if value < 10 else float(round(value))


def _percentile(value: float) -> int:
    return max(0, min(99, round(value)))


def build_tools(ctx: AgentContext) -> list[Callable[..., Any]]:
    framework = ctx.framework
    objectives = list(framework.objectives)
    evidence_ledger = ctx.evidence_ledger

    def track(name: str) -> None:
        ctx.tool_calls.append(name)

    # --------------------------------------------------------------------------
    # helpers shared by the tools
    # --------------------------------------------------------------------------

    def parse_goal(goal: str) -> str | None:
        goal = goal.strip().lower()
        return goal if goal in framework.objectives else None

    def goal_error(goal: str) -> dict[str, Any]:
        return {"error": f"Unknown goal {goal!r}. Goals are: {', '.join(objectives)}."}

    def parse_line(body: str, angle: str) -> tuple[Body, Angle] | str:
        try:
            parsed_body = Body(body.strip().lower())
        except ValueError:
            return f"Unknown planet {body!r}. Use one of: {', '.join(b.value for b in Body)}."
        parsed_angle = _ANGLE_INPUT.get(angle.strip().lower())
        if parsed_angle is None:
            return f"Unknown angle {angle!r}. Use midheaven, lower midheaven, rising or setting."
        return parsed_body, parsed_angle

    def resolve(name: str) -> PlaceRef | str:
        """A reference city if the name matches one, otherwise a geocoded place."""
        head, *qualifiers = [p.strip() for p in name.split(",") if p.strip()] or [""]
        if not head:
            return "No place name was given."
        for city in ctx.directory.search(head, 3):
            if fold(city.name) == fold(head) or fold(city.name).startswith(fold(head)):
                qualifier_ok = (
                    all(
                        q.lower() == city.country_code.lower() or fold(q) in fold(city.name)
                        for q in qualifiers
                    )
                    or not qualifiers
                )
                if qualifier_ok:
                    return city_ref(city)
        try:
            found = ctx.geocoder.search(name, limit=1)
        except GeocodingError:
            found = []
        if found:
            place = found[0]
            return custom_place_ref(place.latitude, place.longitude, place.label)
        return f"Couldn't find a place called {name!r}. Ask the person for the city and country."

    def note_place(place: PlaceRef) -> None:
        evidence_ledger.note_place(fold(place.name.split(",")[0]))

    def evidence_for(place: PlaceRef, c: Contribution) -> dict[str, Any]:
        label = f"{line_label(c.body, c.angle)}, {_km(c.distance_km):g} km from {place.name}"
        evidence_id = evidence_ledger.add(Evidence(c.evidence_id, label, c.theme))
        evidence_ledger.note_distance(c.distance_km)
        evidence_ledger.note_line(c.body, c.angle)
        return {
            "evidence_id": evidence_id,
            "line": line_label(c.body, c.angle),
            "distance_km": _km(c.distance_km),
            "kind": "supportive" if c.valence == Valence.SUPPORTIVE else "friction",
            "traditional_meaning": c.theme,
        }

    def place_payload(
        analysis: PlaceAnalysis,
        goals: list[str],
        *,
        supportive: int = 3,
        friction: int = 2,
    ) -> dict[str, Any]:
        place = analysis.place
        note_place(place)
        out: dict[str, Any] = {"place": place.name, "country": place.country_code, "goals": {}}
        for goal in goals:
            result = analysis.objectives[goal]
            evidence_ledger.note_percentile(result.affinity_percentile)
            contributions = [c for c in result.score.contributions if c.contribution >= 0.03]
            support = [c for c in contributions if c.valence == Valence.SUPPORTIVE][:supportive]
            hard = [c for c in contributions if c.valence == Valence.CHALLENGING][:friction]
            out["goals"][goal] = {
                "strength_tier": result.tier.replace("_", " "),
                "stronger_than_percent_of_reference_cities": _percentile(
                    result.affinity_percentile
                ),
                "supportive_lines": [evidence_for(place, c) for c in support],
                "friction_lines": [evidence_for(place, c) for c in hard],
            }
        return out

    def ranked_payload(ranked: list[RankedCity], goals: list[str]) -> list[dict[str, Any]]:
        return [
            {"rank": r.rank, **place_payload(r.analysis, goals, supportive=2, friction=1)}
            for r in ranked
        ]

    def open_context(place: PlaceRef) -> dict[str, str]:
        if place.in_reference_set:
            return {"city_id": place.key}
        return {"lat": f"{place.latitude}", "lon": f"{place.longitude}", "name": place.name}

    def compare_token(place: PlaceRef) -> str:
        if place.in_reference_set:
            return place.key
        return f"@{place.latitude:.4f},{place.longitude:.4f},{place.name}"

    # --------------------------------------------------------------------------
    # orientation
    # --------------------------------------------------------------------------

    def get_chart_summary() -> dict[str, Any]:
        """Orient yourself: the top places for each life goal, plus the framework's status.
        Call this first when the person asks for an overview or "what should I look at"."""
        track("get_chart_summary")
        summary: dict[str, Any] = {
            "framework": {"version": framework.version, "status": framework.status},
            "reference_city_count": len(ctx.directory.cities),
            "goals": {},
        }
        for goal in objectives:
            ranked = ctx.engine.best_fit(ctx.chart, goal, SUMMARY_LIMIT)
            summary["goals"][goal] = ranked_payload(ranked, [goal])
        return summary

    def get_planetary_lines(planet: str = "", angle: str = "") -> dict[str, Any]:
        """Facts about this chart's planetary lines: which reference cities each passes
        closest to. Give a planet (and optionally an angle: midheaven, lower midheaven,
        rising, setting). At least one is required."""
        track("get_planetary_lines")
        if not planet and not angle:
            return {"error": "Give a planet, an angle, or both."}
        wanted = [
            line
            for line in ctx.chart.lines
            if (not planet or line.body.value == planet.strip().lower())
            and (not angle or line.angle == _ANGLE_INPUT.get(angle.strip().lower()))
        ]
        if not wanted:
            return {"error": f"No line matches planet={planet!r} angle={angle!r}."}
        analyses = ctx.engine.reference_analyses(ctx.chart)
        lines: list[dict[str, Any]] = []
        for line in wanted[:4]:
            near: list[tuple[float, PlaceAnalysis, PlanetaryLineProximity]] = []
            for analysis in analyses:
                prox = next(
                    p for p in analysis.proximities if p.body == line.body and p.angle == line.angle
                )
                near.append((prox.distance_km, analysis, prox))
            near.sort(key=lambda item: (item[0], item[1].place.key))
            label = line_label(line.body, line.angle)
            evidence_ledger.note_line(line.body, line.angle)
            evidence_id = evidence_ledger.add(
                Evidence(
                    f"ev:line:{line.body.value}:{line.angle.value}",
                    f"{label} line",
                    _ANGLE_MEANING[line.angle],
                )
            )
            cities = []
            for km, analysis, _ in near[:5]:
                evidence_ledger.note_distance(km)
                note_place(analysis.place)
                cities.append({"place": analysis.place.name, "distance_km": _km(km)})
            lines.append(
                {
                    "evidence_id": evidence_id,
                    "line": label,
                    "means_in_astrocartography": _ANGLE_MEANING[line.angle],
                    "closest_reference_cities": cities,
                }
            )
        return {"lines": lines}

    def find_nearest_cities(planet: str, angle: str, limit: int = 6) -> dict[str, Any]:
        """The reference cities closest to one planetary line (planet plus angle)."""
        track("find_nearest_cities")
        parsed = parse_line(planet, angle)
        if isinstance(parsed, str):
            return {"error": parsed}
        body, parsed_angle = parsed
        limit = max(1, min(limit, 10))
        rows = []
        for analysis in ctx.engine.reference_analyses(ctx.chart):
            prox = next(
                p for p in analysis.proximities if p.body == body and p.angle == parsed_angle
            )
            rows.append((prox.distance_km, analysis))
        rows.sort(key=lambda item: (item[0], item[1].place.key))
        evidence_ledger.note_line(body, parsed_angle)
        evidence_id = evidence_ledger.add(
            Evidence(
                f"ev:line:{body.value}:{parsed_angle.value}",
                f"{line_label(body, parsed_angle)} line",
                _ANGLE_MEANING[parsed_angle],
            )
        )
        cities = []
        for km, analysis in rows[:limit]:
            evidence_ledger.note_distance(km)
            note_place(analysis.place)
            cities.append({"place": analysis.place.name, "distance_km": _km(km)})
        return {
            "line": line_label(body, parsed_angle),
            "evidence_id": evidence_id,
            "closest_cities": cities,
        }

    def explain_line(planet: str, angle: str) -> dict[str, Any]:
        """What a planetary line is traditionally said to mean for each life goal (from the
        interpretation framework), and where this chart's line runs. For "what does Venus
        setting mean"."""
        track("explain_line")
        parsed = parse_line(planet, angle)
        if isinstance(parsed, str):
            return {"error": parsed}
        body, parsed_angle = parsed
        evidence_ledger.note_line(body, parsed_angle)
        readings = []
        for rule in framework.rules:
            if rule.body == body and rule.angle == parsed_angle:
                evidence_id = evidence_ledger.add(
                    Evidence(
                        f"ev:rule:{rule.id}",
                        f"{line_label(body, parsed_angle)} for {rule.objective}",
                        rule.theme,
                    )
                )
                readings.append(
                    {
                        "evidence_id": evidence_id,
                        "goal": rule.objective,
                        "kind": "supportive" if rule.valence == Valence.SUPPORTIVE else "friction",
                        "traditional_meaning": rule.theme,
                    }
                )
        line = next(x for x in ctx.chart.lines if x.body == body and x.angle == parsed_angle)
        angle_evidence = evidence_ledger.add(
            Evidence(
                f"ev:angle:{parsed_angle.value}",
                f"The {_ANGLE_NAMES[parsed_angle]} angle",
                _ANGLE_MEANING[parsed_angle],
            )
        )
        return {
            "line": line_label(body, parsed_angle),
            "angle_meaning": {"evidence_id": angle_evidence, "text": _ANGLE_MEANING[parsed_angle]},
            "readings_by_goal": readings,
            "reaches_latitudes_up_to": round(line.max_abs_latitude_deg, 1),
            "note": "These readings are traditional interpretations, not scientific findings.",
        }

    # --------------------------------------------------------------------------
    # places
    # --------------------------------------------------------------------------

    def analyse_city(city: str) -> dict[str, Any]:
        """Everything about one place for this chart: the strength tier for each goal, the
        lines that support it and any friction, with distances. The place can be any city."""
        track("analyse_city")
        place = resolve(city)
        if isinstance(place, str):
            return {"error": place}
        analysis = ctx.engine.analyse_place(ctx.chart, place)
        payload = place_payload(analysis, objectives)
        nearest = []
        for prox in analysis.proximities[:4]:
            evidence_ledger.note_line(prox.body, prox.angle)
            evidence_ledger.note_distance(prox.distance_km)
            nearest.append(
                {"line": line_label(prox.body, prox.angle), "distance_km": _km(prox.distance_km)}
            )
        payload["nearest_lines_of_any_kind"] = nearest
        return payload

    def get_score_breakdown(city: str, goal: str) -> dict[str, Any]:
        """The full scoring for one place and one goal: every contributing line with its
        distance, rule weight and traditional meaning. Use when asked "why"."""
        track("get_score_breakdown")
        parsed_goal = parse_goal(goal)
        if parsed_goal is None:
            return goal_error(goal)
        place = resolve(city)
        if isinstance(place, str):
            return {"error": place}
        analysis = ctx.engine.analyse_place(ctx.chart, place)
        result = analysis.objectives[parsed_goal]
        note_place(place)
        evidence_ledger.note_percentile(result.affinity_percentile)
        rows = []
        for c in result.score.contributions:
            row = evidence_for(place, c)
            row["rule_weight"] = c.weight
            row["distance_decay_factor"] = round(c.contribution / c.weight, 3)
            rows.append(row)
        return {
            "place": place.name,
            "goal": parsed_goal,
            "strength_tier": result.tier.replace("_", " "),
            "stronger_than_percent_of_reference_cities": _percentile(result.affinity_percentile),
            "influence_fades_with_distance_over_km": framework.decay.lambda_km,
            "contributions": rows,
            "how_scored": "Each line's pull is its rule weight times exp(-distance / decay length). "
            "Supportive lines combine into the strength; friction lines are counted separately.",
        }

    def recommend_cities(
        goals: list[str],
        mode: str = "best",
        limit: int = 5,
        career_weight: float = 0,
        love_weight: float = 0,
        home_weight: float = 0,
        growth_weight: float = 0,
    ) -> dict[str, Any]:
        """Rank reference cities. mode: 'best' (one goal), 'balanced' (weakest chosen goal as
        strong as possible), 'custom' (weigh goals with the *_weight arguments, any positive
        scale), or 'pareto' (cities nothing else beats on every chosen goal)."""
        track("recommend_cities")
        parsed = [parse_goal(g) for g in goals]
        if not goals or any(g is None for g in parsed):
            return goal_error(", ".join(goals))
        chosen = [g for g in parsed if g is not None]
        limit = max(1, min(limit, 10))
        mode = mode.strip().lower()
        if mode == "best":
            ranked = ctx.engine.best_fit(ctx.chart, chosen[0], limit)
        elif mode == "balanced":
            ranked = ctx.engine.balanced(ctx.chart, chosen, limit)
        elif mode == "custom":
            weights = {
                g: w
                for g, w in (
                    ("career", career_weight),
                    ("love", love_weight),
                    ("home", home_weight),
                    ("growth", growth_weight),
                )  # fmt: skip
                if w > 0
            } or dict.fromkeys(chosen, 1.0)
            ranked = ctx.engine.custom(ctx.chart, weights, limit)
            chosen = list(weights)
        elif mode == "pareto":
            points = ctx.engine.pareto(ctx.chart, chosen)[:limit]
            ranked = [
                RankedCity(rank=i + 1, sort_value=0.0, analysis=p.analysis)
                for i, p in enumerate(points)
            ]
        else:
            return {"error": "mode must be best, balanced, custom or pareto."}
        return {"mode": mode, "goals": chosen, "results": ranked_payload(ranked, chosen)}

    def compare_cities(cities: list[str], goals: list[str] | None = None) -> dict[str, Any]:
        """Compare two to four places side by side for some or all goals."""
        track("compare_cities")
        if not 2 <= len(cities) <= MAX_PLACES:
            return {"error": f"Give between 2 and {MAX_PLACES} places to compare."}
        chosen = objectives if not goals else [g for g in (parse_goal(x) for x in goals) if g]
        if not chosen:
            return goal_error(", ".join(goals or []))
        places = [resolve(c) for c in cities]
        errors = [p for p in places if isinstance(p, str)]
        if errors:
            return {"error": errors[0]}
        analyses = ctx.engine.compare(ctx.chart, [p for p in places if not isinstance(p, str)])
        payloads = [place_payload(a, chosen, supportive=2, friction=1) for a in analyses]
        differences = []
        for goal in chosen:
            ordered = sorted(
                analyses,
                key=lambda a: a.objectives[goal].affinity_percentile,
                reverse=True,
            )
            differences.append(
                {
                    "goal": goal,
                    "strongest_place": ordered[0].place.name,
                    "weakest_place": ordered[-1].place.name,
                }
            )
        return {"places": payloads, "strongest_and_weakest_by_goal": differences}

    # --------------------------------------------------------------------------
    # interface
    # --------------------------------------------------------------------------

    def show_recommendations(goal: str, limit: int = 5) -> dict[str, Any]:
        """Show an interactive card in the chat listing the best places for one goal, each
        with a button that opens the place in the chart panel. Describe the results in text too."""
        track("show_recommendations")
        parsed_goal = parse_goal(goal)
        if parsed_goal is None:
            return goal_error(goal)
        ranked = ctx.engine.best_fit(ctx.chart, parsed_goal, max(1, min(limit, 8)))
        rows = []
        for r in ranked:
            place = r.analysis.place
            note_place(place)
            result = r.analysis.objectives[parsed_goal]
            top = next(
                (c for c in result.score.contributions if c.valence == Valence.SUPPORTIVE), None
            )
            detail = result.tier.replace("_", " ").capitalize()
            if top:
                evidence_ledger.note_distance(top.distance_km)
                evidence_ledger.note_line(top.body, top.angle)
                detail += f", {line_label(top.body, top.angle)} {_km(top.distance_km):g} km away"
            rows.append(
                {
                    "headline": f"{r.rank}. {place.name}, {place.country_code}",
                    "detail": detail,
                    "open_label": f"Open {place.name}",
                    **open_context(place),
                }
            )
        ctx.ui_messages.extend(
            a2ui_messages.recommendations(
                f"Best places for {framework.objectives[parsed_goal].label.lower()}", rows
            )
        )
        return {"shown": True, "places": [r["headline"] for r in rows]}

    def show_comparison(cities: list[str]) -> dict[str, Any]:
        """Show an interactive comparison card in the chat for two to four places, with a
        button that opens the full comparison in the chart panel."""
        track("show_comparison")
        if not 2 <= len(cities) <= MAX_PLACES:
            return {"error": f"Give between 2 and {MAX_PLACES} places."}
        places = [resolve(c) for c in cities]
        errors = [p for p in places if isinstance(p, str)]
        if errors:
            return {"error": errors[0]}
        refs = [p for p in places if not isinstance(p, str)]
        analyses = ctx.engine.compare(ctx.chart, refs)
        lines = []
        for goal in objectives:
            parts = []
            for a in analyses:
                note_place(a.place)
                parts.append(f"{a.place.name} {a.objectives[goal].tier.replace('_', ' ')}")
            lines.append(f"**{framework.objectives[goal].label}:** " + ", ".join(parts))
        ctx.ui_messages.extend(
            a2ui_messages.comparison("Comparison", lines, "|".join(compare_token(p) for p in refs))
        )
        return {"shown": True, "places": [a.place.name for a in analyses]}

    def offer_choices(question: str, options: list[str]) -> dict[str, Any]:
        """Show clickable options in the chat. The person's pick arrives as their next message."""
        track("offer_choices")
        options = [o.strip() for o in options if o.strip()][:5]
        if len(options) < 2:
            return {"error": "Offer at least two options."}
        ctx.ui_messages.extend(a2ui_messages.choices(question, options))
        return {"shown": True}

    def download_report(include_birth_details: bool = False) -> dict[str, Any]:
        """Show a button in the chat that downloads the person's report as a PDF file. Call this
        when they ask to export, download, save or share their report, results or data. Set
        include_birth_details only if they explicitly ask for their birth date, time or place
        to be in the file."""
        track("download_report")
        with_birth = include_birth_details is True
        ctx.ui_messages.extend(
            a2ui_messages.report_download(
                "Your PDF report",
                "Includes your birth date, time and place."
                if with_birth
                else "Birth date, time and place are not written in it.",
                "Download PDF",
                with_birth,
            )
        )
        return {
            "shown": True,
            "format": "PDF",
            "contents": "a summary page, then one page per goal with a map and the top five places",
            "includes_birth_details": with_birth,
            "note": "A card with a Download PDF button is now in the chat; the person taps it.",
        }

    return [
        get_chart_summary,
        get_planetary_lines,
        find_nearest_cities,
        explain_line,
        analyse_city,
        get_score_breakdown,
        recommend_cities,
        compare_cities,
        show_recommendations,
        show_comparison,
        offer_choices,
        download_report,
    ]
