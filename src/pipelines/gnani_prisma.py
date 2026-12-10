"""Gnani Prisma buffered and streaming transcription for AVA calls."""
import asyncio
import json
from dataclasses import dataclass, field

from websockets.asyncio.client import ClientConnection

from src.gnani_prisma import PrismaConfig, connect_stream, transcribe_pcm
from .base import STTComponent, STREAMING_STT_FORMAT_ALIASES


@dataclass
class _Stream:
    socket: ClientConnection
    pending: bytearray = field(default_factory=bytearray)
    final: asyncio.Event = field(default_factory=asyncio.Event)
    finishing: bool = False


class PrismaSTTAdapter(STTComponent):
    supports_streaming = True

    def __init__(self, component_key: str, config: PrismaConfig, defaults: dict | None = None):
        self.component_key = component_key
        self.defaults = defaults or {}
        self.config = config
        self._streams: dict[str, _Stream] = {}

    def _settings(self, options):
        return PrismaConfig(**{**self.config.model_dump(), **{
            k: v for k, v in {**self.defaults, **options}.items() if k in ("stt_model", "language") and v
        }})

    async def validate_connectivity(self, options):
        # Startup must not take a live transcription slot.
        return {"healthy": bool(self.config.api_key), "details": {"validation_level": "configuration"}}

    async def transcribe(self, call_id, audio_pcm16, sample_rate_hz, options):
        return await transcribe_pcm(self._settings(options), audio_pcm16, sample_rate_hz)

    async def start_stream(self, call_id, options, *, sample_rate_hz, fmt):
        if sample_rate_hz != 16000 or fmt not in STREAMING_STT_FORMAT_ALIASES:
            raise ValueError("Prisma streaming requires mono 16 kHz PCM16")
        await self.close_call(call_id)
        self._streams[call_id] = _Stream(await connect_stream(self._settings(options)))

    async def send_audio(self, call_id, audio_pcm16, fmt="pcm16_16k"):
        stream = self._streams[call_id]
        if fmt not in STREAMING_STT_FORMAT_ALIASES or len(audio_pcm16) % 2:
            raise ValueError("Prisma requires aligned PCM16 samples")
        if stream.finishing:
            raise RuntimeError("Prisma stream has ended")
        stream.pending.extend(audio_pcm16)
        while len(stream.pending) >= 1024:
            await stream.socket.send(bytes(stream.pending[:1024]))
            del stream.pending[:1024]

    async def iter_results(self, call_id):
        stream = self._streams[call_id]
        try:
            async for message in stream.socket:
                event = json.loads(message)
                if event.get("type") == "error":
                    raise RuntimeError("Prisma reported a streaming error")
                if event.get("type") == "transcript" and event.get("is_final", True):
                    if stream.finishing:
                        stream.final.set()
                    text = event.get("text")
                    if isinstance(text, str) and text.strip():
                        yield text.strip()
        finally:
            stream.final.set()

    async def stop_stream(self, call_id):
        stream = self._streams.get(call_id)
        if stream is None or stream.finishing:
            return
        stream.finishing = True
        try:
            if stream.pending:
                await stream.socket.send(bytes(stream.pending).ljust(1024, b"\0"))
                stream.pending.clear()
            await stream.socket.send('{"type":"commit"}')
            try:
                await asyncio.wait_for(stream.final.wait(), timeout=3)
            except TimeoutError:
                pass  # Silence may produce no final transcript.
        finally:
            await self.close_call(call_id)

    async def close_call(self, call_id):
        stream = self._streams.pop(call_id, None)
        if stream:
            await stream.socket.close()

    async def stop(self):
        for call_id in list(self._streams):
            await self.close_call(call_id)
