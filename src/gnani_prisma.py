"""Gnani Prisma speech protocol shared by the call engine and the Admin probe."""
import asyncio
import io
import json
import wave

import httpx
from pydantic import BaseModel, Field, model_validator
from websockets.asyncio.client import connect

from src.utils.provider_catalog import provider_default, provider_models

STREAM_URL = "wss://api.vachana.ai/stt/v3/stream"
REST_URL = "https://api.vachana.ai/stt/v3"


class PrismaConfig(BaseModel):
    api_key: str | None = Field(default=None, repr=False)
    stt_model: str = provider_default("gnani_prisma", "stt_model")
    language: str = "en-IN"

    @model_validator(mode="after")
    def validate_model_language(self):
        for model in provider_models("gnani_prisma", "stt"):
            if self.stt_model == model["id"] and (
                self.language in model["languages"] or self.language == "indic-auto" and self.stt_model == "prisma-v3.0"
            ):
                return self
        raise ValueError("Unsupported Prisma model or language")


class _PrismaConnection(connect):
    def process_redirect(self, exc):
        # Never forward the custom API-key header to a redirect.
        return exc


async def connect_stream(config: PrismaConfig):
    if not config.api_key:
        raise ValueError("Gnani API key is missing")
    ws = await _PrismaConnection(STREAM_URL, additional_headers={
        "X-API-Key-ID": config.api_key, "model": config.stt_model,
        "language_code": config.language, "x-sample-rate": "16000",
    }, open_timeout=8, close_timeout=2)
    try:
        ready = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
        if ready.get("type") != "connected" or ready.get("config", {}).get("sample_rate") != 16000:
            raise RuntimeError("Prisma did not accept 16 kHz PCM")
        return ws
    except BaseException:
        await ws.close()
        raise


async def transcribe_pcm(config: PrismaConfig, audio: bytes, rate: int) -> str:
    if not audio:
        return ""
    if rate not in (8000, 16000, 44100, 48000) or len(audio) % 2 or len(audio) > 2 * rate * 30:
        raise ValueError("Prisma expects mono PCM16, at most 30 seconds per request")
    if not config.api_key:
        raise ValueError("Gnani API key is missing")
    clip = io.BytesIO()
    with wave.open(clip, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(audio)
    async with asyncio.timeout(30), httpx.AsyncClient(follow_redirects=False) as client:
        response = await client.post(REST_URL, headers={"X-API-Key-ID": config.api_key},
                                     data={"model": config.stt_model, "language_code": config.language},
                                     files={"audio_file": ("turn.wav", clip.getvalue(), "audio/wav")})
        response.raise_for_status()
        text = response.json().get("transcript")
        if not isinstance(text, str):
            raise RuntimeError("Prisma returned no transcript field")
        return text.strip()
