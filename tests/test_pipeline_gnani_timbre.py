import base64
import json

import pytest
from aiohttp import web

from src import gnani_timbre as protocol
from src.config import AppConfig
from src.pipelines.gnani_timbre import TimbreTTSAdapter
from src.pipelines.orchestrator import PipelineOrchestrator


def test_named_instance_and_model_specific_voice(monkeypatch):
    monkeypatch.setenv("DESK_KEY", "desk")
    cfg = AppConfig(asterisk=dict(host="localhost", username="test", password="test"),
                    llm=dict(initial_greeting="Hi", prompt="Be brief"), default_provider="local",
                    providers={"desk_tts": {"type": "gnani_timbre", "api_key_env": "DESK_KEY",
                                            "tts_model": "timbre-v2.5"},
                               "unused_tts": {"type": "gnani_timbre", "enabled": False}})
    orchestrator = PipelineOrchestrator(cfg)
    adapter = orchestrator._build_component("desk_tts", {})
    assert adapter.config.api_key == "desk"
    assert adapter.config.voice == "Kaveri"
    assert not isinstance(orchestrator._build_component("unused_tts", {}), TimbreTTSAdapter)
    with pytest.raises(ValueError):
        protocol.TimbreConfig(tts_model="timbre-v3.0", voice="Kaveri")


@pytest.mark.parametrize("encoding,rate,container,complete", [
    ("mulaw", 8000, "mulaw", True), ("linear16", 16000, "raw", True), ("alaw", 8000, "alaw", False)])
async def test_synthesis_stream(monkeypatch, encoding, rate, container, complete):
    async def endpoint(request):
        assert request.headers["X-API-Key-ID"] == "fixture"
        payload = await request.json()
        assert payload["audio_config"] == {"container": container, "sample_rate": rate}
        assert (payload["model"], payload["voice"], payload["language"]) == ("timbre-v2.5", "Kaveri", "hi-IN")
        events = [{"status": "streaming_started"}, {"audio": base64.b64encode(b"sound!").decode()}]
        if complete:
            events.append({"is_final": True})
        return web.Response(text="".join(f"data: {json.dumps(event)}\n\n" for event in events),
                            content_type="text/event-stream")
    app = web.Application()
    app.router.add_post("/speech", endpoint)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        monkeypatch.setattr(protocol, "SSE_URL", f"http://127.0.0.1:{runner.addresses[0][1]}/speech")
        adapter = TimbreTTSAdapter("desk_tts", protocol.TimbreConfig(api_key="fixture"),
                                   {"format": {"encoding": encoding, "sample_rate": rate}})
        stream = adapter.synthesize("call", "Hello", {"tts_model": "timbre-v2.5", "language": "hi-IN"})
        assert await anext(stream) == b"sound!"
        if complete:
            with pytest.raises(StopAsyncIteration):
                await anext(stream)
        else:
            with pytest.raises(RuntimeError, match="before completion"):
                await anext(stream)
    finally:
        await runner.cleanup()
