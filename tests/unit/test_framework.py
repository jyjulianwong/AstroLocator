import pytest
import yaml
from pydantic import ValidationError

from astrolocator.astro.bodies import Angle, Body
from astrolocator.recommend.framework import load_framework, parse_framework

MINIMAL = """
version: 1.2.3
status: test
decay: {kind: exponential, lambda_km: 100}
presentation_bands_km: [100]
friction_weight: 0.5
tiers:
  - {name: high, min_percentile: 50}
  - {name: low, min_percentile: 0}
objectives:
  career: {label: Career}
rules:
  - {id: r1, objective: career, body: sun, angle: MC, valence: supportive, weight: 0.8, theme: "recognition"}
"""


def edited(**changes: object) -> str:
    data = yaml.safe_load(MINIMAL)
    data.update(changes)
    return yaml.safe_dump(data)


def test_default_framework_loads_and_covers_every_line() -> None:
    framework = load_framework()
    assert framework.version == "0.1.0"
    assert framework.status == "draft-unvalidated"  # honest label until the owner signs off
    assert set(framework.objectives) == {"career", "love", "home", "growth"}
    assert framework.used_lines() == {(b, a) for b in Body for a in Angle}
    assert len(framework.hash) == 64


def test_hash_ignores_formatting_and_comments() -> None:
    reformatted = "# a comment\n" + MINIMAL.replace("{", "{ ").replace("}", " }")
    assert parse_framework(reformatted).hash == parse_framework(MINIMAL).hash


def test_hash_changes_with_any_content_change() -> None:
    base = parse_framework(MINIMAL).hash
    assert parse_framework(edited(friction_weight=0.6)).hash != base
    data = yaml.safe_load(MINIMAL)
    data["rules"][0]["weight"] = 0.81
    assert parse_framework(yaml.safe_dump(data)).hash != base


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d.update(version="1.2"),
        lambda d: d["rules"][0].update(weight=0),
        lambda d: d["rules"][0].update(weight=1.5),
        lambda d: d["rules"][0].update(body="chiron"),
        lambda d: d["rules"][0].update(valence="neutral"),
        lambda d: d["rules"][0].update(objective="wealth"),
        lambda d: d["rules"].append(dict(d["rules"][0])),  # duplicate id
        lambda d: d["objectives"].update(love={"label": "Love"}),  # objective without rules
        lambda d: d["decay"].update(lambda_km=0),
        lambda d: d.update(tiers=[{"name": "low", "min_percentile": 10}]),
        lambda d: d.update(
            tiers=[{"name": "a", "min_percentile": 0}, {"name": "b", "min_percentile": 50}]
        ),
    ],
)
def test_invalid_frameworks_are_rejected(mutation: object) -> None:
    data = yaml.safe_load(MINIMAL)
    mutation(data)  # type: ignore[operator]
    with pytest.raises(ValidationError):
        parse_framework(yaml.safe_dump(data))


def test_rules_for_objective() -> None:
    framework = load_framework()
    assert all(r.objective == "love" for r in framework.rules_for("love"))
    assert framework.rules_for("nonexistent") == []
