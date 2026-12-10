import pytest
from fastapi import HTTPException

from api import config as api
from services import gnani_timbre_validation as validation


async def test_both_checks_use_the_instance_credential(monkeypatch, tmp_path):
    name = "frontdesk_tts"
    settings = {"type": "gnani_timbre", "capabilities": ["tts"], "api_key_env": "REGIONAL_API_KEY"}
    monkeypatch.setattr(api.settings, "ENV_PATH", str(tmp_path / ".env"))
    monkeypatch.setattr(api, "_read_merged_config_dict", lambda: {"providers": {name: settings}})
    monkeypatch.setattr(api.settings, "CONFIG_PATH", str(tmp_path / "settings.yaml"))
    (tmp_path / "settings.yaml").write_text("providers: {}")
    (tmp_path / ".env").write_text("REGIONAL_API_KEY=fixture\nGNANI_API_KEY=other")
    receipts = []
    async def note(provider, key, status):
        receipts.append((provider, key, status))
    monkeypatch.setattr(validation, "note_http_verification", note)
    seen = []
    async def synthesize(config, text, encoding, rate):
        assert (text, encoding, rate) == ("Hello.", "mulaw", 8000)
        seen.append(config.api_key)
        yield b"sample"
    monkeypatch.setattr(validation, "synthesize_audio", synthesize)
    form = await api.test_provider_connection(api.ProviderTestRequest(name=name, config=settings))
    saved = await api._verify_provider_credentials(name, settings, "gnani_timbre")
    assert form["success"] and saved["status"] == "success"
    assert saved["validation_level"] == form["validation_level"] == "inference"
    assert receipts == [("gnani_timbre", "fixture", 200)] * 2
    assert seen == ["fixture", "fixture"]


async def test_invalid_settings_fail_without_echoing_the_key():
    settings = {"type": "gnani_timbre", "tts_model": "unknown", "api_key": "sensitive-fixture"}
    result = await validation.verify_timbre(settings, settings["api_key"])
    assert not result["success"] and "sensitive-fixture" not in result["message"]
    with pytest.raises(HTTPException) as failure:
        await api._verify_provider_credentials("desk_tts", settings, "gnani_timbre")
    assert failure.value.status_code == 400 and "sensitive-fixture" not in failure.value.detail
