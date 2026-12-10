"""Gnani Prisma model settings."""
from pydantic import BaseModel, Field, model_validator

from src.utils.provider_catalog import provider_default, provider_models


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
