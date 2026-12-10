"""Gnani Timbre model settings."""
from pydantic import BaseModel, Field, model_validator

from src.utils.provider_catalog import provider_default, provider_models, provider_voice_ids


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
