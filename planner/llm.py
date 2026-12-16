"""The AI of the app: one question, one structured answer, from the provider chosen in Settings (at first AI_PROVIDER of .env).

It is called only when the user presses something; nothing is asked again by itself, not even after an error.
"""
from . import config, db

PROVIDERS = {"gemini": "Gemini", "claude": "Claude Haiku 1", "claude2": "Claude Haiku 2"}  # the same Claude, two accounts


class AIError(Exception):
    """The AI did not answer: key, limits, network, timeout."""


def chosen() -> str:
    p = db.kv_get("ai_provider") or config.AI_PROVIDER
    return p if p in PROVIDERS else "claude"


def choose(p: str) -> None:
    if p not in PROVIDERS:
        raise ValueError("unknown AI provider")
    db.kv_set("ai_provider", p)


def _provider(p: str | None = None):
    from . import claude, gemini
    return {"gemini": gemini, "claude": claude, "claude2": claude.second}[p or chosen()]


def options() -> list[dict]:
    """For Settings: the providers, and why one cannot be used."""
    return [{"id": p, "name": name, "on": p == chosen(), "why": _provider(p).available()} for p, name in PROVIDERS.items()]


def available() -> str | None:
    """None if the AI can be called, otherwise why not."""
    return _provider().available()


def ask(system: str, prompt: str, schema: dict, timeout: int | None = None) -> dict:
    """The answer in the shape of the schema, or AIError."""
    why = available()
    if why:
        raise AIError(why)
    return _provider().ask(system, prompt, schema, timeout or config.AI_TIMEOUT)
