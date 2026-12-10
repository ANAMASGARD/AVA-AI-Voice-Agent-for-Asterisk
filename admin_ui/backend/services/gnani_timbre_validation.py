"""Verify speech synthesis using the same Timbre stream as a live call."""
import httpx

from services.checklist import note_http_verification
from src.gnani_timbre import TimbreConfig, synthesize_audio


async def verify_timbre(settings, key):
    try:
        config = TimbreConfig(**{**settings, "api_key": key})
        async for _ in synthesize_audio(config, "Hello.", "mulaw", 8000):
            pass
    except httpx.HTTPStatusError as exc:
        await note_http_verification("gnani_timbre", key, exc.response.status_code)
        message = f"Gnani Timbre rejected synthesis (HTTP {exc.response.status_code})"
    except (ValueError, RuntimeError, httpx.RequestError, TimeoutError):
        message = "Timbre synthesis failed. Check the model, voice, language and credential."
    else:
        await note_http_verification("gnani_timbre", key, 200)
        return {"success": True, "message": "Timbre synthesized a short sample.", "validation_level": "inference"}
    return {"success": False, "message": message, "validation_level": "none"}
