"""Tests for the remaining time sensor when the countdown timer ticks."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from custom_components.pi_hole_v6.api import Api
from custom_components.pi_hole_v6.const import DOMAIN
from custom_components.pi_hole_v6.exceptions import ClientConnectorError
from custom_components.pi_hole_v6.sensor import SENSOR_TYPES
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_URL, EVENT_STATE_CHANGED, STATE_UNAVAILABLE, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.util import dt as dt_util

INTEGRATION = "custom_components.pi_hole_v6"
ENTITY_ID = "sensor.pihole_remaining_until_blocking_mode"
COUNTDOWN_KEY = "Pihole_sensor/global"


def _fill_blocking(api_client: Api, **_: object) -> None:
    """Fill the blocking cache like the live fetch does, with no countdown."""
    api_client.cache_blocking = {"blocking": "enabled", "timer": None}


@pytest.fixture(name="loaded")
async def loaded_fixture(hass: HomeAssistant) -> AsyncIterator[tuple[MockConfigEntry, AsyncMock]]:
    """Load an entry with only the remaining time sensor, and give back the fake live fetch."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="https://pihole.example/api",
        data={CONF_NAME: "Pihole", CONF_URL: "https://pihole.example/api", CONF_PASSWORD: "pw"},
    )
    entry.add_to_hass(hass)
    only_remaining = tuple(item for item in SENSOR_TYPES if item.key == "remaining_until_blocking_mode")

    with (
        patch(f"{INTEGRATION}.PLATFORMS", [Platform.SENSOR]),
        patch(f"{INTEGRATION}.sensor.SENSOR_TYPES", only_remaining),
        patch(f"{INTEGRATION}.async_get_live_data", AsyncMock(side_effect=_fill_blocking)) as live_fetch,
        patch(f"{INTEGRATION}.async_get_stats_data", AsyncMock()),
        patch.object(Api, "call_get_ftl_info_messages", AsyncMock(return_value={})),
        patch.object(Api, "call_logout", AsyncMock()),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        # The first scheduled refresh after the setup is skipped on purpose: get it out of the way.
        await entry.runtime_data.coordinator.async_refresh()

        yield entry, live_fetch

        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


def _record_states(hass: HomeAssistant) -> list[str]:
    """Collect every state the sensor takes from now on, including the short-lived ones."""
    states: list[str] = []

    @callback
    def _record(event: Event) -> None:
        """Keep the new state of the sensor."""
        if event.data["entity_id"] == ENTITY_ID:
            states.append(event.data["new_state"].state)

    hass.bus.async_listen(EVENT_STATE_CHANGED, _record)
    return states


async def _tick(hass: HomeAssistant, times: int = 3) -> None:
    """Fire the one second timer several times."""
    for _ in range(times):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2))
        await hass.async_block_till_done()


@pytest.mark.parametrize("countdown", [None, 300, -1], ids=["no_countdown", "running_countdown", "expired_countdown"])
async def test_tick_leaves_an_unavailable_sensor_alone(
    hass: HomeAssistant, loaded: tuple[MockConfigEntry, AsyncMock], countdown: int | None
) -> None:
    """While Pi-hole is unreachable, the timer writes nothing over the unavailable state and asks for no refresh."""
    entry, live_fetch = loaded
    api = entry.runtime_data.api

    if countdown is not None:
        api.cache_remaining_dates[COUNTDOWN_KEY] = datetime.now(UTC) + timedelta(seconds=countdown)

    live_fetch.side_effect = ClientConnectorError("unreachable")
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE

    states = _record_states(hass)

    with patch.object(entry.runtime_data.coordinator, "async_request_refresh", AsyncMock()) as request_refresh:
        await _tick(hass)

    assert not states
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    request_refresh.assert_not_awaited()


async def test_tick_without_countdown_leaves_the_state_alone(
    hass: HomeAssistant, loaded: tuple[MockConfigEntry, AsyncMock]
) -> None:
    """With no countdown in cache, the state belongs to the coordinator, whatever its value."""
    entry, _ = loaded
    hass.states.async_set(ENTITY_ID, "120")
    states = _record_states(hass)

    with patch.object(entry.runtime_data.coordinator, "async_request_refresh", AsyncMock()) as request_refresh:
        await _tick(hass)

    assert not states
    request_refresh.assert_not_awaited()


async def test_tick_counts_down_then_asks_for_a_refresh(
    hass: HomeAssistant, loaded: tuple[MockConfigEntry, AsyncMock]
) -> None:
    """A running countdown is displayed, and its end asks for fresh data."""
    entry, _ = loaded
    api = entry.runtime_data.api

    with patch.object(entry.runtime_data.coordinator, "async_request_refresh", AsyncMock()) as request_refresh:
        api.cache_remaining_dates[COUNTDOWN_KEY] = datetime.now(UTC) + timedelta(seconds=300)
        await _tick(hass, 1)

        state = hass.states.get(ENTITY_ID)
        assert 298 <= int(state.state) <= 300
        assert "until_date" in state.attributes
        request_refresh.assert_not_awaited()

        states = _record_states(hass)
        api.cache_remaining_dates[COUNTDOWN_KEY] = datetime.now(UTC) - timedelta(seconds=1)
        await _tick(hass, 1)

    assert states[0] == "0"
    assert "-1" not in states
    request_refresh.assert_awaited()
