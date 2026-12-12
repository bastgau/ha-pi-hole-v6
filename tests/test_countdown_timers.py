"""Tests for the life cycle of the one second timers driving the blocking countdown."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from custom_components.pi_hole_v6.api import Api
from custom_components.pi_hole_v6.const import DOMAIN
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

INTEGRATION = "custom_components.pi_hole_v6"
LIST_KEYS = ("pi_hole_entities_sensor_Pihole", "pi_hole_entities_switch_Pihole")


@contextmanager
def _offline() -> Iterator[tuple[AsyncMock, AsyncMock]]:
    """Keep the entry away from the network and replace the work done on each tick, so it can be counted."""
    with (
        patch(f"{INTEGRATION}.PLATFORMS", [Platform.SENSOR, Platform.SWITCH]),
        patch(f"{INTEGRATION}.sensor.SENSOR_TYPES", ()),
        patch(f"{INTEGRATION}.async_get_live_data", AsyncMock()),
        patch(f"{INTEGRATION}.async_get_stats_data", AsyncMock()),
        patch.object(Api, "call_get_ftl_info_messages", AsyncMock(return_value={})),
        patch.object(Api, "call_logout", AsyncMock()),
        patch.object(Api, "cache_blocking", {"blocking": "enabled", "timer": None}, create=True),
        patch(f"{INTEGRATION}.sensor.sensor_update_timer", AsyncMock()) as sensor_tick,
        patch(f"{INTEGRATION}.switch.switch_update_timer", AsyncMock()) as switch_tick,
    ):
        yield sensor_tick, switch_tick


async def _tick(hass: HomeAssistant) -> None:
    """Move the clock far enough for every one second timer to fire once."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2))
    await hass.async_block_till_done()


async def test_timers_stop_with_the_entry(hass: HomeAssistant) -> None:
    """Reloading never piles timers up, and unloading leaves neither a timer nor an entity list behind."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="https://pihole.example/api",
        data={CONF_NAME: "Pihole", CONF_URL: "https://pihole.example/api", CONF_PASSWORD: "pw"},
    )
    entry.add_to_hass(hass)

    with _offline() as (sensor_tick, switch_tick):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        for _ in range(3):
            await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()

        assert entry.state is ConfigEntryState.LOADED
        sensor_tick.reset_mock()
        switch_tick.reset_mock()
        await _tick(hass)

        assert sensor_tick.await_count == 1
        assert switch_tick.await_count == 1

        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        sensor_tick.reset_mock()
        switch_tick.reset_mock()
        await _tick(hass)

        sensor_tick.assert_not_awaited()
        switch_tick.assert_not_awaited()
        assert not [key for key in LIST_KEYS if key in hass.data]
