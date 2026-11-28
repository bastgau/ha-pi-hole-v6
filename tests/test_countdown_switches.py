"""Tests for the switches when the countdown timer ticks.

A group is disabled without any duration on the Pi-hole side: the countdown kept by the integration is the only thing that will ever enable it again.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from custom_components.pi_hole_v6.api import Api
from custom_components.pi_hole_v6.const import DOMAIN
from custom_components.pi_hole_v6.exceptions import ClientConnectorError
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_URL, EVENT_STATE_CHANGED, STATE_UNAVAILABLE, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

INTEGRATION = "custom_components.pi_hole_v6"
GLOBAL_ID = "switch.pihole"
GROUP_ID = "switch.pihole_group_kids"
GLOBAL_KEY = "Pihole_sensor/global"
GROUP_KEY = "Pihole/Kids"


@dataclass
class Setup:
    """What a test needs to drive the loaded entry."""

    api: Api
    coordinator: DataUpdateCoordinator[None]
    live_fetch: AsyncMock
    group_enable: AsyncMock
    blocking_enable: AsyncMock

    async def go_offline(self, hass: HomeAssistant) -> None:
        """Make Pi-hole unreachable and let the coordinator notice it."""
        self.live_fetch.side_effect = ClientConnectorError("unreachable")
        await self.coordinator.async_refresh()
        await hass.async_block_till_done()

    async def go_online(self, hass: HomeAssistant) -> None:
        """Make Pi-hole reachable again and let the coordinator notice it."""
        self.live_fetch.side_effect = _fill_caches
        await self.coordinator.async_refresh()
        await hass.async_block_till_done()


def _fill_caches(api_client: Api, **_: object) -> None:
    """Fill the caches like the live fetch does: blocking enabled, and the group as it was left."""
    group = api_client.cache_groups.get("Kids", {"name": "Kids", "comment": "", "enabled": False, "id": 1})
    api_client.cache_blocking = {"blocking": "enabled", "timer": None}
    api_client.cache_groups = {"Kids": group}


@pytest.fixture(name="setup")
async def setup_fixture(hass: HomeAssistant) -> AsyncIterator[Setup]:
    """Load an entry with the global switch and one disabled group."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="https://pihole.example/api",
        data={CONF_NAME: "Pihole", CONF_URL: "https://pihole.example/api", CONF_PASSWORD: "pw"},
    )
    entry.add_to_hass(hass)

    with (
        patch(f"{INTEGRATION}.PLATFORMS", [Platform.SWITCH]),
        patch(f"{INTEGRATION}.async_get_live_data", AsyncMock(side_effect=_fill_caches)) as live_fetch,
        patch(f"{INTEGRATION}.async_get_stats_data", AsyncMock()),
        patch.object(Api, "call_get_ftl_info_messages", AsyncMock(return_value={})),
        patch.object(Api, "call_logout", AsyncMock()),
        patch.object(Api, "call_group_enable", AsyncMock()) as group_enable,
        patch.object(Api, "call_blocking_enabled", AsyncMock()) as blocking_enable,
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data.coordinator
        # The first scheduled refresh after the setup is skipped on purpose: get it out of the way.
        await coordinator.async_refresh()
        assert hass.states.get(GLOBAL_ID) is not None
        assert hass.states.get(GROUP_ID) is not None

        # The refresh a switch asks for is not what is under test, and its debouncer would outlive the test.
        with patch.object(coordinator, "async_request_refresh", AsyncMock()):
            yield Setup(entry.runtime_data.api, coordinator, live_fetch, group_enable, blocking_enable)

        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


def _count_down(setup: Setup, seconds: int) -> None:
    """Put a countdown in cache for both switches, already over when the number of seconds is negative."""
    until = datetime.now(UTC) + timedelta(seconds=seconds)
    setup.api.cache_remaining_dates[GLOBAL_KEY] = until
    setup.api.cache_remaining_dates[GROUP_KEY] = until


async def _tick(hass: HomeAssistant, times: int = 1) -> None:
    """Fire the one second timer."""
    for _ in range(times):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=2))
        await hass.async_block_till_done()


@pytest.mark.parametrize("seconds", [300, -1], ids=["running", "expired"])
async def test_tick_leaves_unavailable_switches_alone(hass: HomeAssistant, setup: Setup, seconds: int) -> None:
    """While Pi-hole is unreachable, nothing is written, nothing is sent and the countdowns are kept."""
    await setup.go_offline(hass)
    _count_down(setup, seconds)
    writes: list[tuple[str, str]] = []

    @callback
    def _record(event: Event) -> None:
        """Keep every state the switches take, including the short-lived ones."""
        writes.append((event.data["entity_id"], event.data["new_state"].state))

    hass.bus.async_listen(EVENT_STATE_CHANGED, _record)
    await _tick(hass, 3)

    assert not writes
    assert hass.states.get(GLOBAL_ID).state == STATE_UNAVAILABLE
    assert hass.states.get(GROUP_ID).state == STATE_UNAVAILABLE
    setup.group_enable.assert_not_awaited()
    setup.blocking_enable.assert_not_awaited()
    assert set(setup.api.cache_remaining_dates) == {GLOBAL_KEY, GROUP_KEY}


async def test_group_is_enabled_once_pihole_is_back(hass: HomeAssistant, setup: Setup) -> None:
    """A countdown ending during an outage is honoured as soon as Pi-hole answers again."""
    await setup.go_offline(hass)
    _count_down(setup, -1)
    setup.group_enable.side_effect = ClientConnectorError("unreachable")
    await _tick(hass, 3)

    setup.group_enable.side_effect = None
    setup.group_enable.reset_mock()
    await setup.go_online(hass)
    await _tick(hass)

    setup.group_enable.assert_awaited_once_with("Kids")
    assert GROUP_KEY not in setup.api.cache_remaining_dates
    assert hass.states.get(GROUP_ID).state == "on"


async def test_failed_enable_of_a_group_is_tried_again(hass: HomeAssistant, setup: Setup) -> None:
    """Pi-hole can fail before the coordinator notices it: the countdown stays until the group is enabled."""
    setup.api.cache_remaining_dates[GROUP_KEY] = datetime.now(UTC) - timedelta(seconds=1)
    setup.group_enable.side_effect = ClientConnectorError("unreachable")
    await _tick(hass)

    setup.group_enable.assert_awaited()
    assert GROUP_KEY in setup.api.cache_remaining_dates
    assert setup.api.cache_groups["Kids"]["enabled"] is False
    assert hass.states.get(GROUP_ID).state == "off"

    setup.group_enable.side_effect = None
    await _tick(hass)

    assert GROUP_KEY not in setup.api.cache_remaining_dates
    assert setup.api.cache_groups["Kids"]["enabled"] is True
    assert hass.states.get(GROUP_ID).state == "on"


async def test_tick_counts_down_then_enables(hass: HomeAssistant, setup: Setup) -> None:
    """A running countdown is displayed on both switches, and its end enables them."""
    _count_down(setup, 300)
    await _tick(hass)

    for entity_id in (GLOBAL_ID, GROUP_ID):
        attributes = hass.states.get(entity_id).attributes
        assert 298 <= attributes["remaining_seconds"] <= 300
        assert "until_date" in attributes

    setup.group_enable.assert_not_awaited()
    _count_down(setup, -1)
    await _tick(hass)

    setup.group_enable.assert_awaited_once_with("Kids")
    setup.blocking_enable.assert_awaited_once_with()
    assert not setup.api.cache_remaining_dates
