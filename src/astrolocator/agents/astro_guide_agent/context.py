"""Per-turn context the tools close over: the chart, the engine, and the turn's outputs."""

from dataclasses import dataclass, field
from typing import Any

from astrolocator.agents.astro_guide_agent.ledger import EvidenceLedger
from astrolocator.astro.chart import Chart
from astrolocator.geo.cities import CityDirectory
from astrolocator.geo.geocode import Geocoder
from astrolocator.recommend.engine import RecommendationEngine
from astrolocator.recommend.framework import Framework


@dataclass(frozen=True)
class ReportDownload:
    include_birth_details: bool = False


@dataclass
class AgentContext:
    chart: Chart
    engine: RecommendationEngine
    directory: CityDirectory
    framework: Framework
    geocoder: Geocoder
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    # A2UI messages produced by tools this turn, in order.
    ui_messages: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)
    # Set when a tool asks the browser to save the PDF report, which the browser makes itself.
    download: ReportDownload | None = None
