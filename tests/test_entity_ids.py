"""Check that Home Assistant derives every entity id, so that "Recreate entity IDs" works on all of them.

No entity class sets `entity_id` or overrides `suggested_object_id`: the ids come from the device name, the area
and the translated entity name. The tests load a real entry on all six platforms, with the data fetches replaced
by fake ones filling the caches of the client, so nothing reaches the network.

Translations: the harness loads the integration's own `translations/<language>.json` for the language in
`hass.config.language`, so the French and the German cases run through the real loading path.
"""

from __future__ import annotations

from contextlib import ExitStack
import inspect
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.pi_hole_v6 import binary_sensor, button, device_tracker, sensor, switch, update
from custom_components.pi_hole_v6.api import Api
from custom_components.pi_hole_v6.binary_sensor import PiHoleV6BinarySensor
from custom_components.pi_hole_v6.button import PiHoleV6Button
from custom_components.pi_hole_v6.const import CONF_DEVICE_TRACKER_STALE_DAYS, CONF_ENABLE_DEVICE_TRACKER, DOMAIN
from custom_components.pi_hole_v6.device_tracker import PiHoleV6DeviceTracker
from custom_components.pi_hole_v6.sensor import PiHoleV6Sensor, PiHoleV6UnrecordedSensor
from custom_components.pi_hole_v6.switch import PiHoleV6Group, PiHoleV6Switch
from custom_components.pi_hole_v6.update import PiHoleV6UpdateEntity
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_URL, Platform
from homeassistant.generated.languages import LANGUAGES
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from custom_components.pi_hole_v6.entity import PiHoleV6Entity

    from homeassistant.core import HomeAssistant

INTEGRATION = "custom_components.pi_hole_v6"
FIXTURES = Path(__file__).parent / "fixtures"
TRANSLATIONS = Path(__file__).parent.parent / "custom_components" / "pi_hole_v6" / "translations"
URL_1 = "https://pihole-1.example/api"
URL_2 = "https://pihole-2.example/api"
MAC_A = "aa:00:00:00:00:0a"
MAC_C = "aa:00:00:00:00:0c"
SERVER_NAME = "Pi-hole (Pi4)"

# (domain, unique id suffix after "<entry_id>/") -> English entity id, entry named "Pi-hole" without area.
SENSORS: dict[str, str] = {
    "remaining_until_blocking_mode": "sensor.pi_hole_remaining_until_blocking_mode",
    "ads_blocked_today": "sensor.pi_hole_ads_blocked_during_the_last_24_hours",
    "ads_percentage_blocked_today": "sensor.pi_hole_ads_percentage_blocked_during_the_last_24_hours",
    "seen_clients": "sensor.pi_hole_seen_clients",
    "dns_queries_today": "sensor.pi_hole_dns_queries_during_the_last_24_hours",
    "domains_blocked": "sensor.pi_hole_domains_blocked",
    "dns_queries_cached": "sensor.pi_hole_dns_queries_cached",
    "dns_queries_forwarded": "sensor.pi_hole_dns_queries_forwarded",
    "dns_queries_frequency": "sensor.pi_hole_average_number_of_dns_queries",
    "dns_unique_clients": "sensor.pi_hole_dns_unique_clients",
    "dns_unique_domains": "sensor.pi_hole_dns_unique_domains",
    "configured_clients": "sensor.pi_hole_configured_clients",
    "dhcp_leases": "sensor.pi_hole_active_dhcp_leases",
    "latest_data_refresh": "sensor.pi_hole_latest_data_refresh",
    "memory_use": "sensor.pi_hole_memory_usage",
    "cpu_use": "sensor.pi_hole_cpu_usage",
    "cpu_temperature": "sensor.pi_hole_cpu_temperature",
    "privacy_level": "sensor.pi_hole_privacy_level",
    "ftl_info_message_count": "sensor.pi_hole_ftl_diagnosis_messages_count",
    "auth_sessions": "sensor.pi_hole_active_sessions",
    "account_access": "sensor.pi_hole_account_access",
}
BUTTONS: dict[str, str] = {
    "action_flush_arp": "button.pi_hole_flush_the_network_table",
    "action_flush_logs": "button.pi_hole_flush_the_dns_logs",
    "action_gravity": "button.pi_hole_run_gravity",
    "action_restartdns": "button.pi_hole_restart_pihole_ftl",
    "action_refresh_data": "button.pi_hole_refresh_data",
    "action_ftl_purge_diagnosis_messages": "button.pi_hole_purge_ftl_diagnosis_messages",
}
BINARY_SENSORS: dict[str, str] = {"status": "binary_sensor.pi_hole_status"}
UPDATES: dict[str, str] = {
    "core_update_available": "update.pi_hole_core_update",
    "web_update_available": "update.pi_hole_web_interface_update",
    "ftl_update_available": "update.pi_hole_ftl_update",
    "docker_update_available": "update.pi_hole_docker_update",
}

# Platform and unique id suffix of each server device entity, for the table above and the old 1.24 ids.
SERVER_ENTITIES: list[tuple[str, str, str]] = [
    *((Platform.SENSOR, key, entity_id) for key, entity_id in SENSORS.items()),
    *((Platform.BUTTON, key, entity_id) for key, entity_id in BUTTONS.items()),
    *((Platform.BINARY_SENSOR, key, entity_id) for key, entity_id in BINARY_SENSORS.items()),
    *((Platform.UPDATE, key, entity_id) for key, entity_id in UPDATES.items()),
]

# Entity ids in French (`fr.json` translates every key).
FRENCH: dict[str, str] = {
    "cpu_use": "sensor.pi_hole_utilisation_du_processeur",
    "ads_blocked_today": "sensor.pi_hole_publicites_bloquees_durant_les_24_dernieres_heures",
    "cpu_temperature": "sensor.pi_hole_temperature_cpu",
    "latest_data_refresh": "sensor.pi_hole_derniere_actualisation_des_donnees",
    "remaining_until_blocking_mode": "sensor.pi_hole_temps_restant_avant_le_mode_de_blocage",
    "action_gravity": "button.pi_hole_executer_gravity",
    "action_refresh_data": "button.pi_hole_rafraichir_les_donnees",
    "status": "binary_sensor.pi_hole_statut",
    "core_update_available": "update.pi_hole_mise_a_jour_core",
}


def _network_device(label: str) -> dict[str, Any]:
    """Return a fresh copy of one device of the network devices fixture."""
    return json.loads((FIXTURES / "network_devices.json").read_text(encoding="utf-8"))[label]


class World:
    """Load entries on all six platforms, with every fetch replaced by a fake one reading `devices` and `groups`."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Keep the Home Assistant instance and prepare an empty network and one group "Kids"."""
        self.hass = hass
        self.devices: list[dict[str, Any]] = [_network_device("A"), _network_device("C")]
        self.groups: list[str] = ["Kids"]
        self.entries: list[MockConfigEntry] = []

    async def fake_live(self, api_client: Api, **_: Any) -> None:
        """Fill the network device and group caches like the live fetch does."""
        caches = json.loads((FIXTURES / "entity_ids_caches.json").read_text(encoding="utf-8"))
        api_client.cache_summary = caches["summary"]
        api_client.cache_padd = caches["padd"]
        api_client.cache_ftl_info = caches["ftl_info"]
        api_client.cache_blocking = caches["blocking"]
        api_client.cache_network_devices = [dict(device) for device in self.devices]
        api_client.cache_groups = {
            name: {"name": name, "id": index, "comment": None, "enabled": True}
            for index, name in enumerate(self.groups)
        }

    def add_entry(self, name: str = "Pi-hole", url: str = URL_1, *, tracker: bool = True) -> MockConfigEntry:
        """Add an entry to Home Assistant, without loading it."""
        entry = MockConfigEntry(
            domain=DOMAIN,
            unique_id=url,
            data={
                CONF_NAME: name,
                CONF_URL: url,
                CONF_PASSWORD: "pw",
                CONF_ENABLE_DEVICE_TRACKER: tracker,
                CONF_DEVICE_TRACKER_STALE_DAYS: 0,  # The fixture devices are old: the default would hide them.
            },
        )
        entry.add_to_hass(self.hass)
        self.entries.append(entry)
        return entry

    async def setup(self, entry: MockConfigEntry) -> None:
        """Load the entry and wait for its entities."""
        await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED

    async def load(self, name: str = "Pi-hole", url: str = URL_1, *, tracker: bool = True) -> MockConfigEntry:
        """Add an entry and load it."""
        entry = self.add_entry(name, url, tracker=tracker)
        await self.setup(entry)
        return entry

    async def reload(self, entry: MockConfigEntry) -> None:
        """Reload the entry."""
        await self.hass.config_entries.async_reload(entry.entry_id)
        await self.hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED

    def registry_id(self, entry: MockConfigEntry, domain: str, unique_id: str) -> str | None:
        """Return the entity id the registry holds for a unique id of the entry, None when there is none."""
        return er.async_get(self.hass).async_get_entity_id(domain, DOMAIN, unique_id.replace("<entry>", entry.entry_id))

    def entry_of(self, entry: MockConfigEntry, domain: str, unique_id: str) -> er.RegistryEntry:
        """Return the registry entry of a unique id of the entry."""
        entity_id = self.registry_id(entry, domain, unique_id)
        assert entity_id is not None, f"no {domain} entity with unique id {unique_id}"
        registry_entry = er.async_get(self.hass).async_get(entity_id)
        assert registry_entry is not None
        return registry_entry

    def server_device(self, entry: MockConfigEntry) -> dr.DeviceEntry:
        """Return the device of the Pi-hole server."""
        device = dr.async_get(self.hass).async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
        assert device is not None
        return device

    def place_server(self, entry: MockConfigEntry, area: str = "Serverraum", name: str = SERVER_NAME) -> None:
        """Rename the server device and put it in an area, as a user does."""
        area_entry = ar.async_get(self.hass).async_get_area_by_name(area) or ar.async_get(self.hass).async_create(area)
        dr.async_get(self.hass).async_update_device(
            self.server_device(entry).id, area_id=area_entry.id, name_by_user=name
        )

    def regenerated(self, entry: MockConfigEntry, *, reserved: set[str] | None = None) -> dict[str, str]:
        """Return, per current entity id of the entry, the id "Recreate entity IDs" would give."""
        registry = er.async_get(self.hass)
        result: dict[str, str] = {}
        for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            new_id = registry.async_regenerate_entity_id(registry_entry, reserved_entity_ids=reserved)
            if reserved is not None:
                reserved.add(new_id)
            result[registry_entry.entity_id] = new_id
        return result


@pytest.fixture(name="world")
async def world_fixture(hass: HomeAssistant) -> AsyncGenerator[World]:
    """Provide a world with every fetch faked, and unload its entries at the end."""
    instance = World(hass)
    with ExitStack() as stack:
        for patcher in (
            patch.object(PiHoleV6DeviceTracker, "_attr_entity_registry_enabled_default", new=True),
            patch(f"{INTEGRATION}.async_get_live_data", AsyncMock(side_effect=instance.fake_live)),
            patch(f"{INTEGRATION}.async_get_stats_data", AsyncMock()),
            patch.object(Api, "call_get_ftl_info_messages", AsyncMock(return_value={})),
            patch.object(Api, "call_logout", AsyncMock()),
        ):
            stack.enter_context(patcher)
        yield instance
        for entry in instance.entries:
            if entry.state is ConfigEntryState.LOADED:
                await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


def _all_unique_ids(world: World) -> list[tuple[str, str, str]]:
    """Return (domain, unique id, English entity id) of every entity a fresh "Pi-hole" entry creates."""
    return [
        *((domain, f"<entry>/{key}", entity_id) for domain, key, entity_id in SERVER_ENTITIES),
        (Platform.SWITCH, "<entry>/Switch", "switch.pi_hole"),
        (Platform.SWITCH, "<entry>/Pi-hole_group_kids", "switch.pi_hole_group_kids"),
        (Platform.DEVICE_TRACKER, MAC_A, "device_tracker.device_a_lan"),
        (Platform.DEVICE_TRACKER, MAC_C, f"device_tracker.{MAC_C.replace(':', '_')}"),
    ]


# --------------------------------------------------------------------------------------------------
# 1. Fresh install, English
# --------------------------------------------------------------------------------------------------


async def test_fresh_install_english_ids(world: World) -> None:
    """Every entity of the six platforms gets Home Assistant's id, built from the device and the English name."""
    entry = await world.load()

    expected = _all_unique_ids(world)
    for domain, unique_id, entity_id in expected:
        assert world.registry_id(entry, domain, unique_id) == entity_id, unique_id
        assert world.hass.states.get(entity_id) is not None or world.entry_of(entry, domain, unique_id).disabled_by

    registry = er.async_get(world.hass)
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == len(expected)


async def test_registry_fields_leave_the_id_to_home_assistant(world: World) -> None:
    """No entity registers a suggested object id; the base is the English name, None for the main entities."""
    entry = await world.load()
    english = json.loads((TRANSLATIONS / "en.json").read_text(encoding="utf-8"))["entity"]

    for domain, unique_id, _ in _all_unique_ids(world):
        registry_entry = world.entry_of(entry, domain, unique_id)
        assert registry_entry.suggested_object_id is None, unique_id
        assert registry_entry.has_entity_name is True, unique_id

        key = unique_id.removeprefix("<entry>/")
        if domain in {Platform.SWITCH, Platform.DEVICE_TRACKER} and not key.endswith("_group_kids"):
            assert registry_entry.object_id_base is None, unique_id
        elif key.endswith("_group_kids"):
            assert registry_entry.object_id_base == "Group Kids"
        else:
            assert registry_entry.object_id_base == english[domain][key]["name"], unique_id

    assert world.entry_of(entry, Platform.SENSOR, "<entry>/cpu_use").object_id_base == "CPU usage"


async def test_main_switch_takes_the_device_name(world: World) -> None:
    """The main switch is the main feature of its device: its friendly name is the device name."""
    entry = await world.load()

    state = world.hass.states.get("switch.pi_hole")
    assert state is not None
    assert state.attributes["friendly_name"] == "Pi-hole"
    registry_entry = world.entry_of(entry, Platform.SWITCH, "<entry>/Switch")
    assert registry_entry.has_entity_name is True
    assert registry_entry.original_name is None


async def test_main_switch_friendly_name_follows_a_device_rename(world: World) -> None:
    """Renaming the device renames the main switch, like every other entity of the device."""
    entry = await world.load()

    world.place_server(entry, name="Living room Pi-hole")
    await world.hass.async_block_till_done()
    await world.reload(entry)

    state = world.hass.states.get("switch.pi_hole")
    assert state is not None
    assert state.attributes["friendly_name"] == "Living room Pi-hole"
    group = world.hass.states.get("switch.pi_hole_group_kids")
    assert group is not None
    assert group.attributes["friendly_name"] == "Living room Pi-hole Group Kids"


# --------------------------------------------------------------------------------------------------
# 2. Other languages
# --------------------------------------------------------------------------------------------------


async def test_native_language_gives_translated_ids(world: World) -> None:
    """French is a native entity id language: the ids come from fr.json, the group included."""
    world.hass.config.language = "fr"
    entry = await world.load()

    for key, entity_id in FRENCH.items():
        domain = entity_id.split(".", 1)[0]
        assert world.registry_id(entry, domain, f"<entry>/{key}") == entity_id
    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_kids") == "switch.pi_hole_groupe_kids"
    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Switch") == "switch.pi_hole"
    assert world.registry_id(entry, Platform.DEVICE_TRACKER, MAC_A) == "device_tracker.device_a_lan"


async def test_non_native_language_gives_english_ids(world: World) -> None:
    """Russian ships a translation but is not a native entity id language: the ids stay English."""
    world.hass.config.language = "ru"
    entry = await world.load()

    for domain, unique_id, entity_id in _all_unique_ids(world):
        assert world.registry_id(entry, domain, unique_id) == entity_id, unique_id


async def test_partial_translation_falls_back_to_english(world: World) -> None:
    """German lacks `cpu_temperature`: its id is English next to German ones."""
    world.hass.config.language = "de"
    entry = await world.load()

    assert world.registry_id(entry, Platform.SENSOR, "<entry>/cpu_temperature") == "sensor.pi_hole_cpu_temperature"
    assert (
        world.registry_id(entry, Platform.SENSOR, "<entry>/ads_blocked_today")
        == "sensor.pi_hole_werbung_heute_blockiert"
    )
    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_kids") == "switch.pi_hole_gruppe_kids"


async def test_norwegian_bokmal_translation_is_loaded(world: World) -> None:
    """Home Assistant's Norwegian code is `nb` (native): nb.json is loaded and shapes the ids."""
    world.hass.config.language = "nb"
    entry = await world.load()

    assert (
        world.registry_id(entry, Platform.SENSOR, "<entry>/ads_blocked_today")
        == "sensor.pi_hole_annonser_blokkert_i_dag"
    )
    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_kids") == "switch.pi_hole_gruppe_kids"


def test_no_translation_file_uses_an_unknown_language_code() -> None:
    """Every translation file is named after a language Home Assistant knows (`nb`, not `no`)."""
    translations = Path(__file__).parent.parent / "custom_components" / "pi_hole_v6" / "translations"
    assert {path.stem for path in translations.glob("*.json")} <= set(LANGUAGES)


# --------------------------------------------------------------------------------------------------
# 3. Upgrade
# --------------------------------------------------------------------------------------------------


def _preregister_as_1_24(world: World, entry: MockConfigEntry) -> dict[tuple[str, str], str]:
    """Create the registry entries the way 1.24.0 left them, and return their entity ids by (domain, unique id)."""
    registry = er.async_get(world.hass)
    old_ids: dict[tuple[str, str], str] = {}

    def register(domain: str, unique_id: str, object_id: str, **kwargs: Any) -> None:
        registry_entry = registry.async_get_or_create(
            domain,
            DOMAIN,
            unique_id,
            config_entry=entry,
            suggested_object_id=object_id,
            disabled_by=None,
            **kwargs,
        )
        old_ids[domain, unique_id] = registry_entry.entity_id

    for domain, key, _ in SERVER_ENTITIES:
        register(domain, f"{entry.entry_id}/{key}", f"pi_hole_{key}")
    register(Platform.SWITCH, f"{entry.entry_id}/Pi-hole_group_kids", "pi_hole_group_kids", has_entity_name=True)
    register(Platform.SWITCH, f"{entry.entry_id}/Switch", "pi_hole", has_entity_name=False, original_name="Pi-hole")
    register(Platform.DEVICE_TRACKER, MAC_A, "pi_hole_aa_00_00_00_00_0a")
    register(Platform.DEVICE_TRACKER, MAC_C, "pi_hole_aa_00_00_00_00_0c_2")
    return old_ids


async def test_upgrade_keeps_the_entity_ids(world: World) -> None:
    """Entities registered by 1.24.0 keep their id and unique id; only the registry fields are rewritten."""
    entry = world.add_entry()
    old_ids = _preregister_as_1_24(world, entry)
    assert old_ids[Platform.SENSOR, f"{entry.entry_id}/cpu_use"] == "sensor.pi_hole_cpu_use"

    await world.setup(entry)

    registry = er.async_get(world.hass)
    for (domain, unique_id), old_id in old_ids.items():
        registry_entry = registry.async_get(old_id)
        assert registry_entry is not None, old_id
        assert registry_entry.unique_id == unique_id
        assert registry_entry.entity_id == old_id
        assert registry_entry.suggested_object_id is None, old_id
        assert world.hass.states.get(old_id) is not None, old_id
        assert registry.async_get_entity_id(domain, DOMAIN, unique_id) == old_id
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == len(old_ids)

    cpu = registry.async_get("sensor.pi_hole_cpu_use")
    assert cpu is not None
    assert cpu.object_id_base == "CPU usage"
    main = registry.async_get("switch.pi_hole")
    assert main is not None
    assert main.has_entity_name is True
    assert main.original_name is None


# --------------------------------------------------------------------------------------------------
# 4. Recreate entity IDs
# --------------------------------------------------------------------------------------------------


async def test_regeneration_uses_the_area_and_the_device_name(world: World) -> None:
    """The regenerated id of every server entity is `<area>_<device name>_<entity name>`."""
    entry = await world.load()
    world.place_server(entry)

    regenerated = world.regenerated(entry)

    prefix = "serverraum_pi_hole_pi4"
    assert regenerated["sensor.pi_hole_cpu_usage"] == f"sensor.{prefix}_cpu_usage"
    assert regenerated["button.pi_hole_run_gravity"] == f"button.{prefix}_run_gravity"
    assert regenerated["binary_sensor.pi_hole_status"] == f"binary_sensor.{prefix}_status"
    assert regenerated["update.pi_hole_core_update"] == f"update.{prefix}_core_update"
    assert regenerated["switch.pi_hole_group_kids"] == f"switch.{prefix}_group_kids"
    assert regenerated["switch.pi_hole"] == f"switch.{prefix}"
    for domain, _, entity_id in SERVER_ENTITIES:
        assert regenerated[entity_id].startswith(f"{domain}.{prefix}_"), entity_id


async def test_regeneration_after_an_upgrade_gives_the_same_ids(world: World) -> None:
    """An upgraded registry regenerates to the ids a fresh install would, main switch included."""
    entry = world.add_entry()
    _preregister_as_1_24(world, entry)
    await world.setup(entry)
    world.place_server(entry)

    regenerated = world.regenerated(entry)

    prefix = "serverraum_pi_hole_pi4"
    assert regenerated["sensor.pi_hole_cpu_use"] == f"sensor.{prefix}_cpu_usage"
    assert regenerated["button.pi_hole_action_gravity"] == f"button.{prefix}_run_gravity"
    assert regenerated["binary_sensor.pi_hole_status"] == f"binary_sensor.{prefix}_status"
    assert regenerated["update.pi_hole_core_update_available"] == f"update.{prefix}_core_update"
    assert regenerated["switch.pi_hole_group_kids"] == f"switch.{prefix}_group_kids"
    assert regenerated["switch.pi_hole"] == f"switch.{prefix}"


async def test_applying_a_regenerated_id_moves_the_state(world: World) -> None:
    """Renaming one entity to its regenerated id moves its state and keeps its unique id."""
    entry = await world.load()
    world.place_server(entry)
    registry = er.async_get(world.hass)
    old_state = world.hass.states.get("sensor.pi_hole_domains_blocked")
    assert old_state is not None
    new_id = world.regenerated(entry)["sensor.pi_hole_domains_blocked"]

    registry.async_update_entity("sensor.pi_hole_domains_blocked", new_entity_id=new_id)
    await world.hass.async_block_till_done()

    assert new_id == "sensor.serverraum_pi_hole_pi4_domains_blocked"
    assert world.hass.states.get("sensor.pi_hole_domains_blocked") is None
    new_state = world.hass.states.get(new_id)
    assert new_state is not None
    assert new_state.state == old_state.state
    assert registry.async_get(new_id).unique_id == f"{entry.entry_id}/domains_blocked"  # type: ignore[union-attr]


async def test_tracker_regeneration_follows_the_client_device(world: World) -> None:
    """A tracker takes the name and the area of its own client device, never the Pi-hole's."""
    entry = await world.load()
    # The platforms are set up concurrently: on a first setup, a client device may be created before the Pi-hole
    # device and miss its link to it. Users only enable the trackers afterwards, from the options.
    await world.reload(entry)
    world.place_server(entry)
    assert world.regenerated(entry)["device_tracker.device_a_lan"] == "device_tracker.device_a_lan"

    area = ar.async_get(world.hass).async_create("Buero")
    client = dr.async_get(world.hass).async_get_device_by_connection((dr.CONNECTION_NETWORK_MAC, MAC_A), entry.entry_id)
    assert client is not None
    assert client.via_device_id == world.server_device(entry).id
    dr.async_get(world.hass).async_update_device(client.id, area_id=area.id)

    regenerated = world.regenerated(entry)

    assert regenerated["device_tracker.device_a_lan"] == "device_tracker.buero_device_a_lan"
    assert regenerated["device_tracker.aa_00_00_00_00_0c"] == "device_tracker.aa_00_00_00_00_0c"


# --------------------------------------------------------------------------------------------------
# 5. Two entries with the same name
# --------------------------------------------------------------------------------------------------


async def test_two_entries_with_the_same_name_stay_distinct(world: World) -> None:
    """The second "Pi-hole" gets `_2` at creation; after renaming the devices, regeneration keeps the ids apart."""
    first = await world.load(url=URL_1, tracker=False)
    second = await world.load(url=URL_2, tracker=False)

    assert world.registry_id(first, Platform.SENSOR, "<entry>/cpu_use") == "sensor.pi_hole_cpu_usage"
    assert world.registry_id(second, Platform.SENSOR, "<entry>/cpu_use") == "sensor.pi_hole_cpu_usage_2"
    assert world.registry_id(first, Platform.SWITCH, "<entry>/Switch") == "switch.pi_hole"
    assert world.registry_id(second, Platform.SWITCH, "<entry>/Switch") == "switch.pi_hole_2"
    assert world.registry_id(second, Platform.SWITCH, "<entry>/Pi-hole_group_kids") == "switch.pi_hole_group_kids_2"
    assert world.registry_id(second, Platform.UPDATE, "<entry>/core_update_available") == "update.pi_hole_core_update_2"

    world.place_server(first, name="Pi-hole (Pi4)")
    world.place_server(second, name="Pi-hole (Un)")
    reserved: set[str] = set()
    new_first = world.regenerated(first, reserved=reserved)
    new_second = world.regenerated(second, reserved=reserved)

    assert new_first["sensor.pi_hole_cpu_usage"] == "sensor.serverraum_pi_hole_pi4_cpu_usage"
    assert new_second["sensor.pi_hole_cpu_usage_2"] == "sensor.serverraum_pi_hole_un_cpu_usage"
    assert new_first["switch.pi_hole"] == "switch.serverraum_pi_hole_pi4"
    assert new_second["switch.pi_hole_2"] == "switch.serverraum_pi_hole_un"
    assert len(reserved) == len(new_first) + len(new_second)


# --------------------------------------------------------------------------------------------------
# 6. Tracker naming
# --------------------------------------------------------------------------------------------------


async def test_tracker_without_hostname_is_named_after_its_mac(world: World) -> None:
    """A device with a hostname is named after it, one without after its MAC address."""
    entry = await world.load()

    assert world.registry_id(entry, Platform.DEVICE_TRACKER, MAC_A) == "device_tracker.device_a_lan"
    assert world.registry_id(entry, Platform.DEVICE_TRACKER, MAC_C) == "device_tracker.aa_00_00_00_00_0c"
    state = world.hass.states.get("device_tracker.aa_00_00_00_00_0c")
    assert state is not None
    assert state.attributes["friendly_name"] == MAC_C


async def test_tracker_names_that_collide_get_a_suffix(world: World) -> None:
    """A second client with the same hostname, or an id held by another integration, gets `_2`."""
    twin = _network_device("B")
    twin["ips"][0]["name"] = "device-a.lan"
    world.devices = [_network_device("A"), twin]
    er.async_get(world.hass).async_get_or_create(
        Platform.DEVICE_TRACKER, "other_integration", "other-unique-id", suggested_object_id="device_a_lan"
    )
    entry = await world.load()

    ids = {mac: world.registry_id(entry, Platform.DEVICE_TRACKER, mac) for mac in (MAC_A, "aa:00:00:00:00:0b")}
    assert ids[MAC_A] == "device_tracker.device_a_lan_2"
    assert ids["aa:00:00:00:00:0b"] == "device_tracker.device_a_lan_3"


async def test_tracker_id_is_stable_when_a_hostname_appears(world: World) -> None:
    """A hostname learned later changes nothing until the ids are regenerated."""
    entry = await world.load()
    before = world.registry_id(entry, Platform.DEVICE_TRACKER, MAC_C)
    assert before == "device_tracker.aa_00_00_00_00_0c"

    world.devices[1]["ips"][0]["name"] = "device-c.lan"
    await world.reload(entry)

    assert world.registry_id(entry, Platform.DEVICE_TRACKER, MAC_C) == before
    assert world.hass.states.get(before) is not None


# --------------------------------------------------------------------------------------------------
# 7. A new group on a device already in an area
# --------------------------------------------------------------------------------------------------


async def test_new_group_on_a_device_in_an_area_gets_the_area_prefix(world: World) -> None:
    """A group created after the device was placed gets the full id; the older group keeps its id."""
    entry = await world.load()
    world.place_server(entry)

    world.groups = ["Kids", "Guests"]
    await world.reload(entry)

    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_kids") == "switch.pi_hole_group_kids"
    assert (
        world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_guests")
        == "switch.serverraum_pi_hole_pi4_group_guests"
    )


# --------------------------------------------------------------------------------------------------
# 8. Group placeholder
# --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("language", "entity_id", "friendly_name"),
    [
        ("en", "switch.pi_hole_group_kids_room", "Pi-hole Group Kids Room"),
        ("fr", "switch.pi_hole_groupe_kids_room", None),
    ],
)
async def test_group_placeholder_is_substituted(
    world: World, language: str, entity_id: str, friendly_name: str | None
) -> None:
    """The group name fills the placeholder of the name, so ids and names carry it."""
    world.groups = ["Kids Room"]
    world.hass.config.language = language
    entry = await world.load()

    assert world.registry_id(entry, Platform.SWITCH, "<entry>/Pi-hole_group_kids room") == entity_id
    state = world.hass.states.get(entity_id)
    assert state is not None
    if friendly_name is not None:
        assert state.attributes["friendly_name"] == friendly_name
    assert "{" not in state.attributes["friendly_name"]


@pytest.mark.parametrize("path", sorted(TRANSLATIONS.glob("*.json")), ids=lambda path: path.stem)
def test_group_name_translation_has_the_placeholder(path: Path) -> None:
    """Every translation of the group name uses the `{group_name}` placeholder the entity description provides."""
    translation = json.loads(path.read_text(encoding="utf-8"))

    name = translation["entity"]["switch"]["group"]["name"]

    assert "{group_name}" in name
    assert set(re.findall(r"\{([^}]*)\}", name)) == {"group_name"}


# --------------------------------------------------------------------------------------------------
# 9. Guards
# --------------------------------------------------------------------------------------------------

ENTITY_CLASSES = [
    PiHoleV6Sensor,
    PiHoleV6UnrecordedSensor,
    PiHoleV6Button,
    PiHoleV6BinarySensor,
    PiHoleV6UpdateEntity,
    PiHoleV6Switch,
    PiHoleV6Group,
    PiHoleV6DeviceTracker,
]


@pytest.mark.parametrize("cls", ENTITY_CLASSES, ids=lambda cls: cls.__name__)
def test_no_class_overrides_the_suggested_object_id(cls: type[PiHoleV6Entity]) -> None:
    """Home Assistant derives the id: nothing in the class hierarchy below the base entity overrides it."""
    for klass in cls.__mro__:
        if klass.__module__.startswith(INTEGRATION):
            assert "suggested_object_id" not in vars(klass), klass.__name__


@pytest.mark.parametrize(
    "module", [binary_sensor, button, device_tracker, sensor, switch, update], ids=lambda module: module.__name__
)
def test_no_module_sets_an_entity_id(module: Any) -> None:
    """No platform module assigns `entity_id`, which would become a suggested object id."""
    source = inspect.getsource(module)

    assert not re.search(r"\.entity_id\s*=[^=]", source)
    assert "create_entity_id_name" not in source


def _entities() -> list[Any]:
    """Build one entity of each class, around a mock coordinator."""
    coordinator = MagicMock()
    coordinator.name = "Pi-hole"
    api = MagicMock()
    hole_data = MagicMock()
    hole_data.api = api
    hole_data.coordinator = coordinator
    group_description = MagicMock()
    return [
        PiHoleV6Sensor(api, coordinator, "id", sensor.SENSOR_TYPES[0]),
        PiHoleV6UnrecordedSensor(api, coordinator, "id", sensor.SENSOR_TYPES[0]),
        PiHoleV6Button(api, coordinator, coordinator, "id", button.BUTTON_TYPES[0]),
        PiHoleV6BinarySensor(api, coordinator, "id", binary_sensor.BINARY_SENSOR_TYPES[0]),
        PiHoleV6UpdateEntity(api, coordinator, "id", update.UPDATE_ENTITY_TYPES[0]),
        PiHoleV6Switch(api, coordinator, "id", MagicMock()),
        PiHoleV6Group(hole_data, "id", group_description, {"name": "Kids"}),
        PiHoleV6DeviceTracker(api, coordinator, "id", {"hwaddr": MAC_A, "ips": []}),
    ]


@pytest.mark.parametrize("index", range(len(ENTITY_CLASSES)))
def test_a_new_entity_has_no_entity_id(index: int) -> None:
    """The constructor leaves `entity_id` unset: the platform assigns it from the registry."""
    entity = _entities()[index]

    assert entity.entity_id is None


def test_main_switch_is_named_after_its_device() -> None:
    """The main switch has no name of its own and does not override `name`."""
    main = _entities()[ENTITY_CLASSES.index(PiHoleV6Switch)]

    assert main._attr_name is None  # pylint: disable=protected-access
    assert main.has_entity_name is True
    assert main.name is None
    assert "name" not in vars(PiHoleV6Switch)
