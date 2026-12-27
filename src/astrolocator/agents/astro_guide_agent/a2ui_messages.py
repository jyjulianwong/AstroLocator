"""A2UI v1.0 surfaces the chat embeds, built from tool results by code.

The model decides *that* a card should appear and for which places or goal; it never
writes UI, and never supplies the numbers on the card: they come from the deterministic
engine. Clicks come back as standard A2UI actions (see `Action`), which the client turns into
panel navigation, the next message, or the PDF report.
"""

from enum import StrEnum
from typing import Any
from uuid import uuid4

VERSION = "1.0"
CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"

Message = dict[str, Any]


class Action(StrEnum):
    """Every button action a surface can fire. The client handles each by the same name
    (`client/src/lib/useChat.ts`); add a new button here first."""

    OPEN_CITY = "open_city"
    OPEN_COMPARE = "open_compare"
    CHOOSE = "choose"
    DOWNLOAD_REPORT = "download_report"


def _surface(components: list[dict[str, Any]]) -> list[Message]:
    surface_id = f"surface_{uuid4().hex[:8]}"
    return [
        {"version": VERSION, "createSurface": {"surfaceId": surface_id, "catalogId": CATALOG_ID}},
        {
            "version": VERSION,
            "updateComponents": {"surfaceId": surface_id, "components": components},
        },
    ]


def _text(component_id: str, text: str, variant: str = "body") -> dict[str, Any]:
    return {"id": component_id, "component": "Text", "text": text, "variant": variant}


def _button(
    component_id: str, label_id: str, action: Action, context: dict[str, str]
) -> list[dict[str, Any]]:
    return [
        {
            "id": component_id,
            "component": "Button",
            "child": label_id,
            "action": {"event": {"name": action.value, "context": context}},
        }
    ]


def recommendations(title: str, rows: list[dict[str, str]]) -> list[Message]:
    """rows: {"headline", "detail", "open_label", and either "city_id" or "lat"/"lon"/"name"}."""
    components: list[dict[str, Any]] = [
        {
            "id": "root",
            "component": "Column",
            "children": ["title", *[f"row_{i}" for i in range(len(rows))]],
        },
        _text("title", f"**{title}**"),
    ]
    for i, row in enumerate(rows):
        context = {k: row[k] for k in ("city_id", "lat", "lon", "name") if k in row}
        components += [
            {
                "id": f"row_{i}",
                "component": "Column",
                "children": [f"row_{i}_text", f"row_{i}_open"],
            },
            _text(f"row_{i}_text", f"**{row['headline']}**  \n{row['detail']}"),
            *_button(f"row_{i}_open", f"row_{i}_label", Action.OPEN_CITY, context),
            _text(f"row_{i}_label", row["open_label"]),
        ]
    return _surface(components)


def comparison(title: str, lines: list[str], places_token: str) -> list[Message]:
    """lines: one markdown line per goal; places_token: '|'-joined compare tokens."""
    components: list[dict[str, Any]] = [
        {
            "id": "root",
            "component": "Column",
            "children": ["title", *[f"line_{i}" for i in range(len(lines))], "open"],
        },
        _text("title", f"**{title}**"),
        *[_text(f"line_{i}", line) for i, line in enumerate(lines)],
        *_button("open", "open_label", Action.OPEN_COMPARE, {"places": places_token}),
        _text("open_label", "Open the full comparison"),
    ]
    return _surface(components)


def choices(question: str, options: list[str]) -> list[Message]:
    buttons = [f"option_{n}" for n in range(len(options))]
    components: list[dict[str, Any]] = [
        {"id": "root", "component": "Column", "children": ["question", "options"]},
        _text("question", question),
        {"id": "options", "component": "Row", "children": buttons},
    ]
    for button, option in zip(buttons, options, strict=True):
        components += [
            *_button(button, f"{button}_label", Action.CHOOSE, {"option": option}),
            _text(f"{button}_label", option),
        ]
    return _surface(components)


def report_download(
    title: str, description: str, button_label: str, include_birth_details: bool
) -> list[Message]:
    """The PDF is made in the browser, so the surface carries the request, not the file."""
    components: list[dict[str, Any]] = [
        {"id": "root", "component": "Column", "children": ["title", "description", "download"]},
        _text("title", f"**{title}**"),
        _text("description", description),
        *_button(
            "download",
            "download_label",
            Action.DOWNLOAD_REPORT,
            {"include_birth_details": "true" if include_birth_details else "false"},
        ),
        _text("download_label", button_label),
    ]
    return _surface(components)
