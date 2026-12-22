import json
import logging

from astrolocator.common.logging import JSONFormatter


def record(**extra: object) -> logging.LogRecord:
    made = logging.LogRecord("t", logging.INFO, __file__, 1, "chat turn", (), None)
    for key, value in extra.items():
        setattr(made, key, value)
    return made


def test_structured_data_is_included() -> None:
    line = json.loads(
        JSONFormatter().format(record(data={"tools": ["analyse_city"], "llm_calls": 2}))
    )
    assert line["message"] == "chat turn"
    assert line["data"] == {"tools": ["analyse_city"], "llm_calls": 2}


def test_plain_records_have_no_data_field() -> None:
    assert "data" not in json.loads(JSONFormatter().format(record()))
