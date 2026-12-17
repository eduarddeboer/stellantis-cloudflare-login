"""Migration/identity contract in the real HA pytest harness, with synthetic data.

Copied into the disposable upstream tests package by CI after the original
82-test inventory has been verified. No live OAuth, MQTT or vehicle commands.
"""
from copy import deepcopy
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.recorder import history
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.stellantis_vehicles import async_migrate_entry
from custom_components.stellantis_vehicles.const import DOMAIN, INTEGRATION_VERSION, INTEGRATION_IS_BETA
from custom_components.stellantis_vehicles.client.registry import create_client
from custom_components.stellantis_vehicles.client.psa.client import StellantisVehicles
from .test_psa_setup import VIN, STATUS, psa_entry
from .test_config_flow import PSA_OAUTH


def existing_data():
    expires = (dt_util.utcnow() + timedelta(hours=1)).isoformat()
    return {
        "mobile_app": "MyPeugeot", "country_code": "NL", "customer_id": "AP-TEST",
        "remote_commands": True, "notifications": False, "anonymize_logs": False,
        "mqtt_live_updates": False,
        "oauth": {"access_token": "old-access", "refresh_token": "old-refresh", "expires_in": expires},
        "mqtt": {"access_token": "mqtt-access", "refresh_token": "mqtt-refresh",
                 "expires_in": expires, "refresh_token_expires_at": expires},
        "vehicles": {VIN: {"number_refresh_interval": 120, "switch_abrp_sync": False}},
    }


def add_entry(hass, version, data, unique_id="AP-TEST_MyPeugeot_NL"):
    entry = MockConfigEntry(domain=DOMAIN, version=version, minor_version=1,
                            title="MyPeugeot", unique_id=unique_id, data=data,
                            options={"test_option": True})
    entry.add_to_hass(hass)
    return entry


async def test_current_stable_entry_is_unchanged_by_candidate(hass):
    original = existing_data()
    entry = add_entry(hass, 20261201, deepcopy(original))
    identity = (entry.entry_id, entry.unique_id, entry.version, entry.minor_version)
    assert INTEGRATION_VERSION == 20261201 and INTEGRATION_IS_BETA
    assert await async_migrate_entry(hass, entry)
    assert dict(entry.data) == original
    assert dict(entry.options) == {"test_option": True}
    assert (entry.entry_id, entry.unique_id, entry.version, entry.minor_version) == identity
    assert isinstance(create_client(hass, entry.data), StellantisVehicles)


async def test_older_calendar_entry_migration_preserves_tokens_and_merges_vehicle_settings(hass):
    original = existing_data()
    original[VIN] = {"number_refresh_interval": 60, "number_battery_charging_limit": 85}
    entry = add_entry(hass, 20260801, deepcopy(original), unique_id="AP-TEST")
    entry_id = entry.entry_id
    assert await async_migrate_entry(hass, entry)
    assert entry.entry_id == entry_id
    assert entry.unique_id == "AP-TEST_MyPeugeot_NL"
    assert entry.version == 20260801  # Upstream beta convention.
    assert VIN not in entry.data
    assert entry.data["vehicles"][VIN] == {
        "number_refresh_interval": 120, "number_battery_charging_limit": 85,
        "switch_abrp_sync": False,
    }
    for key in ("oauth", "mqtt", "remote_commands", "customer_id",
                "notifications", "anonymize_logs", "mqtt_live_updates"):
        assert entry.data[key] == original[key]
    snapshot = deepcopy(dict(entry.data))
    assert await async_migrate_entry(hass, entry)
    assert dict(entry.data) == snapshot  # Beta migration is idempotent.
    assert dict(entry.options) == {"test_option": True}


async def test_reload_preserves_user_renamed_soc_and_device_identity(hass, psa_entry):
    registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    entry = psa_entry
    battery = registry.async_get_entity_id("sensor", DOMAIN, f"{VIN}_battery")
    assert battery and hass.states.get(battery).state == "64"
    renamed = "sensor.test_ev_soc_existing"
    registry.async_update_entity(battery, new_entity_id=renamed, name="Existing EV SOC")
    await hass.async_block_till_done()
    before = {e.unique_id: (e.entity_id, e.id, e.device_id)
              for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    devices = {d.id for d in dr.async_entries_for_config_entry(device_registry, entry.entry_id)}
    tokens = {key: deepcopy(entry.data[key]) for key in ("oauth", "mqtt")}
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = {e.unique_id: (e.entity_id, e.id, e.device_id)
             for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert after == before
    assert {d.id for d in dr.async_entries_for_config_entry(device_registry, entry.entry_id)} == devices
    assert registry.async_get(renamed).name == "Existing EV SOC"
    assert hass.states.get(renamed).state == "64"
    assert {key: entry.data[key] for key in tokens} == tokens


async def test_manual_reauth_updates_existing_entry_without_erasing_mqtt_or_vehicle_settings(hass):
    original = existing_data()
    original["remote_commands"] = False
    original["oauth_code_url"] = "https://testworker.example.workers.dev/"
    original["oauth_worker_api_key"] = "test-only-key-abcdefghijklmnopqrstuvwxyz"
    entry = add_entry(hass, INTEGRATION_VERSION, deepcopy(original))
    entry_id, unique_id = entry.entry_id, entry.unique_id
    hass.config.components.update({"frontend", "http", "webhook"})

    async def submit(result, data):
        return await hass.config_entries.flow.async_configure(result["flow_id"], data)

    with patch("custom_components.stellantis_vehicles.async_setup_entry", AsyncMock(return_value=True)), \
         patch("custom_components.stellantis_vehicles.async_unload_entry", AsyncMock(return_value=True)), \
         patch(f"{PSA_OAUTH}.get_access_token", AsyncMock(return_value={
             "access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600})), \
         patch(f"{PSA_OAUTH}.get_oauth_code", AsyncMock()) as remote:
        result = await entry.start_reauth_flow(hass)
        assert result["step_id"] == "reauth_confirm"
        result = await submit(result, {})
        assert result["step_id"] == "oauth_mode"
        result = await submit(result, {"oauth_manual_mode": True})
        assert result["step_id"] == "oauth_manual"
        result = await submit(result, {"oauth_code": "synthetic-code"})
        assert result["step_id"] == "get_access_token"
        result = await submit(result, {"remote_commands": False})
        assert result["step_id"] == "options"
        result = await submit(result, {"notifications": False, "anonymize_logs": False})
        assert result["type"] == "abort" and result["reason"] == "reauth_successful"
        await hass.async_block_till_done()
        remote.assert_not_awaited()
    assert hass.config_entries.async_get_entry(entry_id) is entry
    assert entry.unique_id == unique_id
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert entry.data["oauth"]["access_token"] == "new-access"
    assert entry.data["oauth"]["refresh_token"] == "new-refresh"
    for key in original.keys() - {"oauth"}:
        assert entry.data[key] == original[key]
    assert dict(entry.options) == {"test_option": True}
    assert "password" not in entry.data


class TestRecorderContinuity:
    @pytest.fixture
    async def mock_recorder_before_hass(self, async_test_recorder):
        """Initialize recorder database fixture before HA (upstream fixture contract)."""

    async def test_recorder_retains_soc_history_after_reload(self, hass, recorder_mock, psa_entry):
        """Use HA's real recorder and query history through its public API."""
        entry = psa_entry
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{VIN}_battery")
        assert entity_id and hass.states.get(entity_id).state == "64"
        await async_wait_recording_done(hass)
        updated = deepcopy(STATUS)
        updated["energies"][0]["level"] = 61
        coordinator = entry.runtime_data.coordinators[0]
        # Upstream intentionally rejects equal or older vehicle timestamps.
        # Prove that safety behavior before feeding fresh synthetic telemetry.
        with patch.object(entry.runtime_data, "get_vehicle_status", AsyncMock(return_value=deepcopy(updated))):
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            assert hass.states.get(entity_id).state == "64"
        updated["updatedAt"] = "2026-11-25T10:01:00Z"
        updated["energies"][0]["createdAt"] = updated["updatedAt"]
        updated["energy"][0]["updatedAt"] = updated["updatedAt"]
        with patch.object(entry.runtime_data, "get_vehicle_status", AsyncMock(return_value=updated)):
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            assert hass.states.get(entity_id).state == "61"
            await async_wait_recording_done(hass)
        # Reload with a newer provider sample, not the fixture's old timestamp.
        reloaded = deepcopy(STATUS)
        reloaded["updatedAt"] = "2026-11-25T10:02:00Z"
        reloaded["energies"][0]["createdAt"] = reloaded["updatedAt"]
        reloaded["energy"][0]["updatedAt"] = reloaded["updatedAt"]
        with patch.object(StellantisVehicles, "get_vehicle_status", AsyncMock(return_value=reloaded)):
            assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{VIN}_battery") == entity_id
        assert hass.states.get(entity_id).state == "64"
        await async_wait_recording_done(hass)
        recorded = await hass.async_add_executor_job(history.get_last_state_changes, hass, 20, entity_id)
        values = [state.state for state in recorded[entity_id] if state.state in ("64", "61")]
        assert values[-3:] == ["64", "61", "64"], values
