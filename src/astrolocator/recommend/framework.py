"""The versioned, configurable interpretation framework.

Everything astrological lives in a YAML file, validated here; no weight is hard-coded in
Python. The framework carries a `version` and a content `hash` (over the canonical parsed
content, so whitespace and comments don't change it); both are returned with every
result. Changing the framework never changes a chart or its `chart_id`.
"""

import hashlib
import json
import re
from enum import StrEnum
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from astrolocator.astro.bodies import Angle, Body

DEFAULT_FRAMEWORK = "v0.1.1.yaml"
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


class Valence(StrEnum):
    SUPPORTIVE = "supportive"
    CHALLENGING = "challenging"


class Decay(BaseModel):
    kind: Literal["exponential"] = "exponential"
    lambda_km: float = Field(gt=0)


class Tier(BaseModel):
    name: str
    min_percentile: float = Field(ge=0, le=100)


class Objective(BaseModel):
    label: str


class Rule(BaseModel):
    id: str
    objective: str
    body: Body
    angle: Angle
    valence: Valence
    weight: float = Field(gt=0, le=1)
    theme: str = Field(min_length=3)


class Framework(BaseModel):
    version: str
    status: str
    decay: Decay
    presentation_bands_km: list[float]
    combine: Literal["noisy_or"] = "noisy_or"
    friction_weight: float = Field(ge=0)
    tiers: list[Tier]
    objectives: dict[str, Objective]
    rules: list[Rule]

    @field_validator("version")
    @classmethod
    def _semver(cls, value: str) -> str:
        if not _SEMVER.match(value):
            raise ValueError("version must be MAJOR.MINOR.PATCH")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "Framework":
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate rule ids")
        unknown = {r.objective for r in self.rules} - set(self.objectives)
        if unknown:
            raise ValueError(f"rules reference unknown objectives: {sorted(unknown)}")
        for objective in self.objectives:
            if not any(r.objective == objective for r in self.rules):
                raise ValueError(f"objective {objective!r} has no rules")
        floors = [t.min_percentile for t in self.tiers]
        if not self.tiers or min(floors) != 0 or floors != sorted(floors, reverse=True):
            raise ValueError("tiers must descend and end at min_percentile 0")
        return self

    @property
    def hash(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def rules_for(self, objective: str) -> list[Rule]:
        return [r for r in self.rules if r.objective == objective]

    def used_lines(self) -> set[tuple[Body, Angle]]:
        return {(r.body, r.angle) for r in self.rules}


def parse_framework(text: str) -> Framework:
    return Framework.model_validate(yaml.safe_load(text))


def load_framework(path: Path | None = None) -> Framework:
    if path is not None:
        return parse_framework(path.read_text(encoding="utf-8"))
    text = (
        resources.files("astrolocator.data")
        .joinpath("interpretation")
        .joinpath(DEFAULT_FRAMEWORK)
        .read_text(encoding="utf-8")
    )
    return parse_framework(text)
