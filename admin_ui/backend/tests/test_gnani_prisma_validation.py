import pytest
from fastapi import HTTPException

from api import config as api
from services import gnani_prisma_validation as validation


async def test_both_checks_use_the_instance_credential(monkeypatch, tmp_path):
    name = "frontdesk_stt"
    settings = {"type": "gnani_prisma", "capabilities": ["stt"], "api_key_env": "REGIONAL_API_KEY"}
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
    class Socket:
        async def close(self):
            seen.append("closed")

    async def connect(config):
        seen.append(config.api_key)
        return Socket()
    monkeypatch.setattr(validation, "connect_stream", connect)
    form = await api.test_provider_connection(api.ProviderTestRequest(name=name, config=settings))
    saved = await api._verify_provider_credentials(name, settings, "gnani_prisma")
    assert form["success"] and saved["status"] == "success"
    assert saved["validation_level"] == form["validation_level"] == "authentication"
    assert receipts == [("gnani_prisma", "fixture", 200)] * 2
    assert seen == ["fixture", "closed"] * 2


async def test_invalid_settings_fail_without_echoing_the_key():
    settings = {"type": "gnani_prisma", "stt_model": "unknown", "api_key": "sensitive-fixture"}
    result = await validation.verify_prisma(settings, settings["api_key"])
    assert not result["success"] and "sensitive-fixture" not in result["message"]
    with pytest.raises(HTTPException) as failure:
        await api._verify_provider_credentials("desk_stt", settings, "gnani_prisma")
    assert failure.value.status_code == 400 and "sensitive-fixture" not in failure.value.detail
