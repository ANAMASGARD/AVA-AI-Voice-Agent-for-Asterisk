import asyncio
import json

import pytest
from aiohttp import web
from websockets.asyncio.server import serve

from src import gnani_prisma as protocol
from src.config import AppConfig
from src.pipelines.gnani_prisma import PrismaSTTAdapter
from src.pipelines.orchestrator import PipelineOrchestrator


def test_named_instances_keep_their_credential(monkeypatch):
    monkeypatch.setenv("DESK_KEY", "desk")
    monkeypatch.setenv("GNANI_API_KEY", "shared")
    cfg = AppConfig(asterisk=dict(host="localhost", username="test", password="test"),
                    llm=dict(initial_greeting="Hi", prompt="Be brief"), default_provider="local",
                    providers={"desk_stt": {"type": "gnani_prisma", "api_key_env": "DESK_KEY"},
                               "other_stt": {"type": "gnani_prisma", "enabled": False}})
    orchestrator = PipelineOrchestrator(cfg)
    assert orchestrator._build_component("desk_stt", {}).config.api_key == "desk"
    assert not isinstance(orchestrator._build_component("other_stt", {}), PrismaSTTAdapter)
    with pytest.raises(ValueError):
        protocol.PrismaConfig(stt_model="prisma-v2.5", language="indic-auto")


@pytest.mark.parametrize("model", ["prisma-v2.5", "prisma-v3.0"])
async def test_stream_preserves_frames_and_emits_only_finals(monkeypatch, model):
    frames = []
    async def service(socket):
        assert socket.request.headers["X-API-Key-ID"] == "fixture"
        assert socket.request.headers["model"] == model
        await socket.send(json.dumps({"type": "connected", "config": {"sample_rate": 16000}}))
        await socket.send(json.dumps({"type": "transcript", "is_final": False, "text": "par"}))
        async for message in socket:
            if isinstance(message, bytes):
                frames.append(message)
            else:
                assert json.loads(message) == {"type": "commit"}
                await socket.send(json.dumps({"type": "transcript", "is_final": True, "text": " final "}))
                break
    async with serve(service, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(protocol, "STREAM_URL", f"ws://127.0.0.1:{port}")
        adapter = PrismaSTTAdapter("desk_stt", protocol.PrismaConfig(stt_model=model, api_key="fixture"))
        await adapter.start_stream("call", {}, sample_rate_hz=16000, fmt="pcm16_16k")
        async def read():
            return [item async for item in adapter.iter_results("call")]
        reader = asyncio.create_task(read())
        await adapter.send_audio("call", b"a" * 800)
        await adapter.send_audio("call", b"b" * 400)
        await adapter.stop_stream("call")
        assert await reader == ["final"]
        assert frames == [b"a" * 800 + b"b" * 224, b"b" * 176 + bytes(848)]
        await adapter.close_call("call")


async def test_rest_sends_a_bounded_wav(monkeypatch):
    async def endpoint(request):
        assert request.headers["X-API-Key-ID"] == "fixture"
        fields = await request.post()
        assert fields["model"] == "prisma-v3.0" and fields["language_code"] == "hi-IN"
        wav = fields["audio_file"].file.read()
        assert wav.startswith(b"RIFF") and wav.endswith(bytes(640))
        return web.json_response({"transcript": "hello"})
    app = web.Application()
    app.router.add_post("/stt", endpoint)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        monkeypatch.setattr(protocol, "REST_URL", f"http://127.0.0.1:{runner.addresses[0][1]}/stt")
        adapter = PrismaSTTAdapter("desk_stt", protocol.PrismaConfig(api_key="fixture"))
        assert await adapter.transcribe("call", bytes(640), 16000, {"language": "hi-IN"}) == "hello"
        assert await adapter.transcribe("call", b"", 16000, {}) == ""
        with pytest.raises(ValueError):
            await adapter.transcribe("call", bytes(960002), 16000, {})
    finally:
        await runner.cleanup()
