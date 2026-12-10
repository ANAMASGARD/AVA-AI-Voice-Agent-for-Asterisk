"""Verify the configured Prisma model by opening its authenticated 16 kHz stream."""
from websockets.exceptions import InvalidStatus, WebSocketException

from services.checklist import note_http_verification
from src.gnani_prisma import PrismaConfig, connect_stream


async def verify_prisma(settings, key):
    try:
        config = PrismaConfig(**{**settings, "api_key": key})
        ws = await connect_stream(config)
        await ws.close()
    except InvalidStatus as exc:
        await note_http_verification("gnani_prisma", key, exc.response.status_code)
        message = f"Gnani Prisma rejected the connection (HTTP {exc.response.status_code})"
    except (ValueError, RuntimeError, OSError, WebSocketException):
        message = "Prisma connection failed. Check the model, language, credential and available sessions."
    else:
        await note_http_verification("gnani_prisma", key, 200)
        return {"success": True, "message": "Prisma accepted the configured stream. No audio was sent.",
                "validation_level": "authentication"}
    return {"success": False, "message": message, "validation_level": "none"}
