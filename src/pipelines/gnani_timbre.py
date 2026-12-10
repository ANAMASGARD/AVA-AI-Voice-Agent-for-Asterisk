"""Streaming Gnani Timbre playback for AVA telephony profiles."""
from contextlib import aclosing

from src.gnani_timbre import TimbreConfig, synthesize_audio
from .base import TTSComponent


class TimbreTTSAdapter(TTSComponent):
    wideband_output_format = {"encoding": "linear16", "sample_rate": 16000}

    def __init__(self, component_key: str, config: TimbreConfig, defaults: dict):
        self.component_key = component_key
        self.config = config
        self.defaults = defaults

    async def validate_connectivity(self, options):
        # Synthesis uses quota. Reserve a real probe for an operator's Test action.
        return {"healthy": bool(self.config.api_key), "details": {"validation_level": "configuration"}}

    async def synthesize(self, call_id, text, options):
        settings = {**self.defaults, **options}
        overrides = {k: settings[k] for k in ("tts_model", "voice", "language") if settings.get(k)}
        values = self.config.model_dump()
        if overrides.get("tts_model", self.config.tts_model) != self.config.tts_model:
            values.pop("voice", None)
        config = TimbreConfig(**{**values, **overrides})
        fmt = settings.get("format") or settings.get("target_format") or {}
        stream = synthesize_audio(config, text, fmt.get("encoding", "mulaw"), int(fmt.get("sample_rate", 8000)))
        async with aclosing(stream):
            async for chunk in stream:
                yield chunk
