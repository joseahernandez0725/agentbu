"""Fakes for the Nebius client tests: a scripted ``openai`` stand-in, a log sink and canned completions."""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import httpx
import openai
from pydantic import BaseModel

from agentbu.config import ModelRate, Settings

MODEL = "fake/model"
REQ = httpx.Request("POST", "http://fake.invalid/v1/chat/completions")


class Verdict(BaseModel):
    classification: str


def make_settings(**kw) -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="test-key",
        NEBIUS_MODEL_RATES={MODEL: ModelRate(input_per_1k=0.5, output_per_1k=1.5)},
        **kw,
    )


def completion(content: str, prompt: int = 1000, completion_tokens: int = 2000):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion_tokens),
    )


class FakeOpenAI:
    """Replays scripted outcomes (values returned, exceptions raised)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class FakeSink:
    def __init__(self):
        self.rows: list[tuple] = []

    async def log_nebius_call(self, business_id, entry):
        self.rows.append((business_id, entry))
