from pathlib import Path


def load_prompt(agent_module_file: str) -> str:
    """The system prompt in `prompts/system.md` beside an agent's module (pass `__file__`)."""
    return (Path(agent_module_file).parent / "prompts" / "system.md").read_text(encoding="utf-8")
