"""Gnani Timbre speech synthesis shared by the call engine and the Admin probe."""
import asyncio
import base64
import json
from collections.abc import AsyncIterator

import httpx
from pydantic import BaseModel, Field, model_validator

from src.utils.provider_catalog import provider_default, provider_models, provider_voice_ids

SSE_URL = "https://api.vachana.ai/api/v1/tts/sse"


class TimbreConfig(BaseModel):
    api_key: str | None = Field(default=None, repr=False)
    tts_model: str = provider_default("gnani_timbre", "tts_model")
    voice: str | None = None
    language: str = "en-IN"

    @model_validator(mode="after")
    def validate_voice_language(self):
        voices = provider_voice_ids("gnani_timbre", self.tts_model)
        if not voices or self.voice and self.voice not in voices:
            raise ValueError("Select a voice supported by the Timbre model")
        if not any(m["id"] == self.tts_model and (self.language == "auto" or self.language in m["languages"])
                   for m in provider_models("gnani_timbre", "tts")):
            raise ValueError("Unsupported Timbre language")
        self.voice = self.voice or voices[0]
        return self


async def synthesize_audio(config: TimbreConfig, text: str, encoding: str, rate: int) -> AsyncIterator[bytes]:
    if not text.strip():
        return
    if not config.api_key:
        raise ValueError("Gnani API key is missing")
    if encoding in ("mulaw", "ulaw", "mu-law") and rate == 8000:
        container = "mulaw"
    elif encoding == "alaw" and rate == 8000:
        container = "alaw"
    elif encoding in ("linear16", "pcm16", "slin16") and rate in (8000, 16000):
        container = "raw"
    else:
        raise ValueError("Unsupported Timbre call audio format")
    payload = {"model": config.tts_model, "language": config.language, "voice": config.voice,
               "text": text, "audio_config": {"sample_rate": rate, "container": container}}
    emitted = False
    async with asyncio.timeout(60), httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
        async with client.stream("POST", SSE_URL, json=payload, headers={"X-API-Key-ID": config.api_key}) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:])
                if "error" in event:
                    raise RuntimeError("Timbre reported a synthesis error")
                if event.get("audio"):
                    chunk = base64.b64decode(event["audio"], validate=True)
                    if chunk:
                        emitted = True
                        yield chunk
                if event.get("is_final") is True:
                    if not emitted:
                        raise RuntimeError("Timbre returned no audio")
                    return
    raise RuntimeError("Timbre stream ended before completion")
