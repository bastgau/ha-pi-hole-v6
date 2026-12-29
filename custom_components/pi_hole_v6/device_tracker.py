"""Support for device tracking via Pi-hole network devices."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import TYPE_CHECKING, Any, cast

from homeassistant.components.device_tracker import (
    ScannerEntity,  # pyright: ignore[reportPrivateImportUsage]
    SourceType,  # pyright: ignore[reportPrivateImportUsage]
)
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import (
    ATTRIBUTION,
    CONF_DEVICE_TRACKER_MAC_LIST,
    CONF_DEVICE_TRACKER_STALE_DAYS,
    CONF_DEVICE_TRACKER_WHITELIST,
    CONF_ENABLE_DEVICE_TRACKER,
    DEFAULT_DEVICE_TRACKER_MAC_LIST,
    DEFAULT_DEVICE_TRACKER_STALE_DAYS,
    DEFAULT_DEVICE_TRACKER_WHITELIST,
    DEFAULT_ENABLE_DEVICE_TRACKER,
    DOMAIN,
)
from .helper import create_entity_id_name, get_consider_home, parse_mac_list

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import Event, HomeAssistant
    from homeassistant.helpers.device_registry import EventDeviceRegistryUpdatedData
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import PiHoleV6ConfigEntry
    from .api import Api as PiholeAPI
    from .presence import PiHoleV6PresenceCoordinator, PresenceSnapshot


def _build_mac_filter(entry: PiHoleV6ConfigEntry) -> Callable[[str], bool]:
    """Build a predicate that decides whether a MAC address should be tracked.

    Reads the whitelist/blacklist mode and address list from the config entry options.
    An empty list disables filtering entirely, regardless of the selected mode. The list
    may contain MAC addresses (including Pi-hole's "ip-x.x.x.x" pseudo-MACs) and/or IP
    addresses, but this predicate only ever matches against the MAC address itself. It is
    used where only a MAC is known, such as for a device Pi-hole no longer reports.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the filter options.

    Returns:
        Callable[[str], bool]: A predicate returning True if the given (lowercase) MAC address should be tracked.

    """
    address_list = parse_mac_list(entry.data.get(CONF_DEVICE_TRACKER_MAC_LIST, DEFAULT_DEVICE_TRACKER_MAC_LIST))

    if not address_list:
        return lambda _mac: True

    is_whitelist = entry.data.get(CONF_DEVICE_TRACKER_WHITELIST, DEFAULT_DEVICE_TRACKER_WHITELIST)

    if is_whitelist:
        return lambda mac: mac in address_list
    return lambda mac: mac not in address_list


def _build_device_filter(entry: PiHoleV6ConfigEntry) -> Callable[[dict[str, Any]], bool]:
    """Build a predicate that decides whether a network device should be tracked.

    Like `_build_mac_filter`, but also matches the device's current IP addresses
    against the list, so devices can be filtered by IP as well as by MAC address.
    This requires the full Pi-hole device dict and can therefore only be used where
    the current cache is available, not when only a stored MAC is known.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the filter options.

    Returns:
        Callable[[dict[str, Any]], bool]: A predicate returning True if the given device should be tracked.

    """
    address_list = parse_mac_list(entry.data.get(CONF_DEVICE_TRACKER_MAC_LIST, DEFAULT_DEVICE_TRACKER_MAC_LIST))

    if not address_list:
        return lambda _device: True

    is_whitelist = entry.data.get(CONF_DEVICE_TRACKER_WHITELIST, DEFAULT_DEVICE_TRACKER_WHITELIST)

    def _device_addresses(device: dict[str, Any]) -> set[str]:
        return {device["hwaddr"].lower()} | {ip_info["ip"] for ip_info in device["ips"]}

    if is_whitelist:
        return lambda device: bool(_device_addresses(device) & address_list)
    return lambda device: not _device_addresses(device) & address_list


def _is_ip_address(address: str) -> bool:
    """Tell whether an entry of the address list is an IP address.

    Args:
        address (str): The entry of the address list.

    Returns:
        bool: True for an IPv4 or IPv6 address, False otherwise, including for a MAC address.

    """
    try:
        ip_address(address)
    except ValueError:
        return False
    return True


def _build_purge_filter(entry: PiHoleV6ConfigEntry, devices: list[dict[str, Any]]) -> Callable[[str], bool]:
    """Build the predicate used to purge the registries at startup, where only a stored MAC is known.

    A device that Pi-hole currently reports is matched on its MAC and IP addresses, like at runtime.
    For the others only the MAC is known: with a whitelist holding IP addresses, nothing tells whether
    they are allowed, so they are kept.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the filter options.
        devices (list[dict[str, Any]]): The network devices currently reported by Pi-hole.

    Returns:
        Callable[[str], bool]: A predicate returning True if the given (lowercase) MAC address must be kept.

    """
    current_devices = {device["hwaddr"].lower(): device for device in devices}
    address_list = parse_mac_list(entry.data.get(CONF_DEVICE_TRACKER_MAC_LIST, DEFAULT_DEVICE_TRACKER_MAC_LIST))
    is_device_allowed = _build_device_filter(entry)
    is_mac_allowed = _build_mac_filter(entry)
    keep_unknown = _is_whitelist_active(entry) and any(_is_ip_address(address) for address in address_list)

    def _is_kept(mac: str) -> bool:
        if (device := current_devices.get(mac)) is not None:
            return is_device_allowed(device)
        return keep_unknown or is_mac_allowed(mac)

    return _is_kept


def _last_query(device: dict[str, Any]) -> int | None:
    """Return the time of the last DNS query of a network device, when it is usable.

    Args:
        device (dict[str, Any]): The network device data dict.

    Returns:
        int | None: The Unix timestamp when `lastQuery` is an integer greater than 0, None when it is absent, null, 0, a boolean, negative or not an integer.

    """
    value: Any = device.get("lastQuery")
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def _is_whitelist_active(entry: PiHoleV6ConfigEntry) -> bool:
    """Tell whether the address list is used as a whitelist and holds at least one address.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the filter options.

    Returns:
        bool: True in whitelist mode with a non-empty list, False otherwise.

    """
    address_list = parse_mac_list(entry.data.get(CONF_DEVICE_TRACKER_MAC_LIST, DEFAULT_DEVICE_TRACKER_MAC_LIST))
    return bool(address_list) and bool(entry.data.get(CONF_DEVICE_TRACKER_WHITELIST, DEFAULT_DEVICE_TRACKER_WHITELIST))


def is_stale_filter_enabled(entry: PiHoleV6ConfigEntry) -> bool:
    """Tell whether the stale device setting applies: a number of days is set and no whitelist is active.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the options.

    Returns:
        bool: True when stale devices are ignored at creation.

    """
    days: Any = entry.data.get(CONF_DEVICE_TRACKER_STALE_DAYS, DEFAULT_DEVICE_TRACKER_STALE_DAYS)
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        return False
    return not _is_whitelist_active(entry)


def _build_stale_filter(entry: PiHoleV6ConfigEntry, now: datetime) -> Callable[[dict[str, Any]], bool]:
    """Build a predicate that decides whether a network device is stale.

    A device is stale when it has no usable last query, or when it is older than the configured
    number of days. Nothing is stale when the setting is 0 or when a whitelist is active.

    Args:
        entry (PiHoleV6ConfigEntry): The config entry providing the options.
        now (datetime): The current time, taken once per cycle.

    Returns:
        Callable[[dict[str, Any]], bool]: A predicate returning True for a device to ignore as stale.

    """
    if not is_stale_filter_enabled(entry):
        return lambda _device: False

    limit = (
        now.timestamp() - int(entry.data.get(CONF_DEVICE_TRACKER_STALE_DAYS, DEFAULT_DEVICE_TRACKER_STALE_DAYS)) * 86400
    )

    def _is_stale(device: dict[str, Any]) -> bool:
        last_query = _last_query(device)
        return last_query is None or last_query < limit

    return _is_stale


def _has_registered_entity(entity_registry: er.EntityRegistry, entry_id: str, mac: str) -> bool:
    """Tell whether this config entry already has a device_tracker entity for a MAC address.

    `ScannerEntity.unique_id` returns the MAC address and ignores `_attr_unique_id`, so entities are
    registered under the bare lowercase colon-separated MAC. The `{entry_id}/{mac}` form is checked too,
    in case an older registration used it. Only entities of this config entry count: another Pi-hole
    entry may track the same MAC.

    Args:
        entity_registry (er.EntityRegistry): The entity registry.
        entry_id (str): The id of the config entry.
        mac (str): The lowercase MAC address of the device.

    Returns:
        bool: True when a device_tracker entity of this entry is registered for the MAC.

    """
    for unique_id in (mac, f"{entry_id}/{mac}"):
        entity_id = entity_registry.async_get_entity_id(Platform.DEVICE_TRACKER, DOMAIN, unique_id)
        if entity_id is None:
            continue
        registered = entity_registry.async_get(entity_id)
        if registered is not None and registered.config_entry_id == entry_id:
            return True
    return False


def _purge_network_devices(
    hass: HomeAssistant,
    entry: PiHoleV6ConfigEntry,
    is_mac_allowed: Callable[[str], bool] = lambda _mac: False,  # pyright: ignore[reportUnknownLambdaType]
) -> None:
    """Remove device_tracker entities and their network devices from the registries.

    Removes any network device (and its device_tracker entity) already present in the
    registries for this config entry whose MAC address is rejected by `is_mac_allowed`.
    This also catches devices that are no longer part of the current Pi-hole cache.

    Args:
        hass (HomeAssistant): The Home Assistant instance.
        entry (PiHoleV6ConfigEntry): The config entry owning the entities and devices.
        is_mac_allowed (Callable[[str], bool]): Predicate deciding whether a MAC address should still be tracked. Defaults to always False, removing every network device (used when device tracking is fully disabled).

    """
    entity_registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        if entity_entry.domain != "device_tracker":
            continue
        mac = entity_entry.unique_id.rsplit("/", 1)[-1]
        if not is_mac_allowed(mac):
            entity_registry.async_remove(entity_entry.entity_id)

    device_registry = dr.async_get(hass)
    for device_entry in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        device_macs = {mac for conn_type, mac in device_entry.connections if conn_type == dr.CONNECTION_NETWORK_MAC}
        if device_macs and not any(is_mac_allowed(mac) for mac in device_macs):
            device_registry.async_remove_device(device_entry.id)


def _device_display_name(device: dict[str, Any]) -> str:
    """Return the best display name for a network device.

    Picks the first non-null hostname from the device's IP list, falling
    back to the MAC address when no hostname is known.

    Args:
        device (dict[str, Any]): The network device data dict.

    Returns:
        str: The hostname if found, otherwise the MAC address.

    """
    for ip_info in device["ips"]:
        name: str | None = ip_info.get("name")
        if name:
            return name
    return device["hwaddr"].lower()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PiHoleV6ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Pi-hole V6 device tracker from network devices.

    Creates a device tracker entity for each network device known to Pi-hole.
    New devices appearing in subsequent coordinator updates are automatically added.
    If network device tracking is disabled, any previously created device tracker
    entities and their associated network device entries are removed from their
    respective registries.

    Args:
        hass (HomeAssistant): The Home Assistant instance.
        entry (PiHoleV6ConfigEntry): The config entry providing runtime data.
        async_add_entities (AddConfigEntryEntitiesCallback): Callback to register new entities.

    """
    if not entry.data.get(CONF_ENABLE_DEVICE_TRACKER, DEFAULT_ENABLE_DEVICE_TRACKER):
        _purge_network_devices(hass, entry)
        return

    hole_data = entry.runtime_data
    server_unique_id = entry.entry_id

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)

    _purge_network_devices(hass, entry, _build_purge_filter(entry, hole_data.api.cache_network_devices))

    tracked_macs: set[str] = set()
    tracked_entities: dict[str, PiHoleV6DeviceTracker] = {}
    _add_lock = asyncio.Lock()

    async def _async_add_remove_trackers() -> None:
        """Add new devices and remove entities excluded by the current filter.

        Devices that Pi-hole simply stops reporting keep their entity, which then
        naturally reports as not_home. Only devices rejected by the whitelist or
        blacklist filter (matched against MAC and current IP addresses) are actively
        removed. A stale device only gets no new entity: an entity that already exists
        (tracked, or kept in the entity registry across a restart) is never removed for it.

        """
        async with _add_lock:
            is_device_allowed = _build_device_filter(entry)

            # Staleness is read from the cache only when it is fresh. After a failed refresh no
            # device is created on that basis: only the ones that already have an entity.
            is_stale: Callable[[dict[str, Any]], bool]
            if hole_data.coordinator.last_update_success:
                is_stale = _build_stale_filter(entry, datetime.now(UTC))
            else:
                stale_enabled = is_stale_filter_enabled(entry)

                def _stale_when_enabled(_device: dict[str, Any]) -> bool:
                    return stale_enabled

                is_stale = _stale_when_enabled

            new_entities: list[PiHoleV6DeviceTracker] = []
            current_devices: dict[str, dict[str, Any]] = {}

            for device in hole_data.api.cache_network_devices:
                mac: str = device["hwaddr"].lower()
                current_devices[mac] = device

                if not is_device_allowed(device):
                    continue

                if mac not in tracked_macs:
                    # Stale devices only skip the creation; one that already has an entity is attached again.
                    if is_stale(device) and not _has_registered_entity(entity_registry, entry.entry_id, mac):
                        continue

                    tracked_macs.add(mac)

                    # via_device_id expects the registry id of the server device
                    server_device = next(
                        (
                            device_entry
                            for device_entry in dr.async_entries_for_config_entry(device_registry, entry.entry_id)
                            if (DOMAIN, server_unique_id) in device_entry.identifiers
                        ),
                        None,
                    )

                    device_registry.async_get_or_create(
                        config_entry_id=entry.entry_id,
                        connections={(dr.CONNECTION_NETWORK_MAC, mac)},
                        manufacturer=device.get("macVendor") or None,
                        model="Network device",
                        name=_device_display_name(device),
                        via_device_id=server_device.id if server_device else None,  # pyright: ignore[reportCallIssue]
                    )

                    entity = PiHoleV6DeviceTracker(
                        hole_data.api,
                        hole_data.coordinator,
                        server_unique_id,
                        device,
                        hole_data.coordinator_presence,
                    )
                    new_entities.append(entity)
                    tracked_entities[mac] = entity

            # A tracked device currently reported by Pi-hole and rejected by the filter
            # is actively removed. A device simply absent from Pi-hole's response keeps
            # its entity, which naturally reports as not_home via ScannerEntity.
            excluded: list[str] = [
                mac for mac in tracked_macs if mac in current_devices and not is_device_allowed(current_devices[mac])
            ]

            for mac in excluded:
                if mac in tracked_entities:
                    await tracked_entities.pop(mac).async_remove()
                tracked_macs.discard(mac)

            if new_entities:
                async_add_entities(new_entities, update_before_add=True)

    await _async_add_remove_trackers()

    @callback
    def _schedule_add_remove_trackers() -> None:
        """Schedule adding and removing trackers when coordinator updates."""
        entry.async_create_task(hass, _async_add_remove_trackers())

    entry.async_on_unload(hole_data.coordinator.async_add_listener(_schedule_add_remove_trackers))

    @callback
    def _forget_manually_removed_device(event: Event[EventDeviceRegistryUpdatedData]) -> None:
        """Forget a manually removed network device so it can be recreated later.

        When the user removes a network device from the UI, it disappears from
        `tracked_macs`/`tracked_entities` bookkeeping so that, if Pi-hole reports it
        again on a later refresh, a fresh entity is created for it instead of the
        removal being silently undone by the next tracker cycle.

        Args:
            event (Event[EventDeviceRegistryUpdatedData]): The device registry update event.

        """
        if event.data["action"] != "remove":
            return

        for conn_type, mac in event.data["device"]["connections"]:
            if conn_type == dr.CONNECTION_NETWORK_MAC:
                tracked_macs.discard(mac)
                tracked_entities.pop(mac, None)

    entry.async_on_unload(hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, _forget_manually_removed_device))


class PiHoleV6DeviceTracker(  # pyright: ignore[reportIncompatibleVariableOverride]  # pylint: disable=too-many-instance-attributes
    CoordinatorEntity[DataUpdateCoordinator[None]],
    ScannerEntity,
):
    """Representation of a device tracked via Pi-hole network data.

    Each tracked device gets its own entry in the Home Assistant device registry,
    identified by its MAC address and created by `async_setup_entry`. This entity
    attaches to that device registry entry through the MAC connection of its `device_info`.

    Attributes:
        api (PiholeAPI): The Pi-hole API client instance.
        _attr_attribution (str): The attribution displayed with the entity state.
        _attr_has_entity_name (bool): Whether the entity name is relative to its device.
        _attr_translation_key (str): The translation key of the entity name.
        _unrecorded_attributes (frozenset[str]): The state attributes excluded from the recorder.
        _mac (str): The MAC address of the tracked device.
        _hostname (str): The hostname of the tracked device.
        _ip_address (str): The IP address of the tracked device.
        _presence (PiHoleV6PresenceCoordinator | None): The presence coordinator reading the query log, None when the presence refresh is disabled.
        _reported_connected (bool | None): The last connection state written to the state machine, None before the first one.
        _attr_unique_id (str): The unique identifier of the entity.
        _attr_device_info (DeviceInfo): The device information of the entity, holding only the MAC connection of the tracked device.
        entity_id (str): The entity id of the entity.

    """

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "network_device"

    # Query counters move on every refresh for any active device. Keeping them out of the recorder lets
    # the stored attributes stay constant, so they are deduplicated instead of being written again for
    # every device on every cycle. They remain available live.
    _unrecorded_attributes = frozenset(
        {
            "num_queries",
            "last_query",
        }
    )

    def __init__(
        self,
        api: PiholeAPI,
        coordinator: DataUpdateCoordinator[None],
        server_unique_id: str,
        device: dict[str, Any],
        presence: PiHoleV6PresenceCoordinator | None = None,
    ) -> None:
        """Initialize a Pi-hole V6 device tracker entity.

        Args:
            api (PiholeAPI): The Pi-hole API client instance.
            coordinator (DataUpdateCoordinator[None]): The data update coordinator.
            server_unique_id (str): A unique identifier for the server entry.
            device (dict[str, Any]): The network device data dict containing hwaddr, macVendor, ips, lastQuery, and other fields.
            presence (PiHoleV6PresenceCoordinator | None): The presence coordinator, None when the presence refresh is disabled. Defaults to None.

        """
        super().__init__(coordinator)
        self.api = api
        self._presence = presence
        self._reported_connected: bool | None = None

        self._mac: str = device["hwaddr"].lower()
        self._hostname: str | None = None
        self._ip_address: str | None = None

        self._attr_unique_id = f"{server_unique_id}/{self._mac}"
        # Only the MAC connection: it resolves to the device created in `async_setup_entry`.
        self._attr_device_info = DeviceInfo(connections={(dr.CONNECTION_NETWORK_MAC, self._mac)})

        name: str = coordinator.name
        raw_name: str = f"device_tracker.{name}_{self._mac.replace(':', '_')}"
        self.entity_id = create_entity_id_name(raw_name)

    def _find_device(self) -> dict[str, Any] | None:
        """Find the current network device entry for this MAC address.

        Updates cached hostname and IP address when found.

        Returns:
            dict[str, Any] | None: The device dict if found, None otherwise.

        """
        for device in self.api.cache_network_devices:
            if device["hwaddr"].lower() == self._mac:
                # Pick the first non-null hostname from the IP list
                for ip_info in device["ips"]:
                    name: str | None = ip_info.get("name")
                    if name:
                        self._hostname = name
                        break

                # Pick the most recently seen IP address
                best_ip: str | None = None
                best_seen: int = 0
                for ip_info in device["ips"]:
                    seen: int = ip_info.get("lastSeen", 0)
                    if seen > best_seen:
                        best_seen = seen
                        best_ip = ip_info["ip"]
                self._ip_address = best_ip

                return device
        return None

    @property
    def name(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]  # pylint: disable=redundant-returns-doc
        """Return the name of the entity within the device.

        Returns None so the entity uses the device name directly,
        avoiding duplication like "berlin berlin".

        Returns:
            str | None: None, letting HA use the device name.

        """
        return None

    @property
    def source_type(self) -> SourceType:
        """Return the source type of the device tracker.

        Returns:
            SourceType: Always ROUTER since the data comes from Pi-hole.

        """
        return SourceType.ROUTER

    def _last_activity(self, device: dict[str, Any]) -> float | None:
        """Return the time of the latest activity of the device.

        It is the newest of its last query in the network table and in the query log. Both measure the same thing, a DNS query, with a different precision and delay. The time read from the query log is a Pi-hole time of a query that really took place, so it can never make the device appear active longer than that query allows.

        Args:
            device (dict[str, Any]): The network device data dict.

        Returns:
            float | None: The Unix time of the latest activity, None when neither source knows one.

        """
        times: list[float] = []

        last_query = _last_query(device)
        if last_query is not None:
            times.append(float(last_query))

        snapshot = cast("PresenceSnapshot | None", self._presence.data) if self._presence is not None else None
        if snapshot is not None:
            from_query_log = snapshot.last_seen_by_mac.get(self._mac)
            if from_query_log is not None:
                times.append(from_query_log)

        return max(times) if times else None

    @property
    def is_connected(self) -> bool:
        """Return True if the device was active recently.

        A device is considered connected if its latest activity is within the away delay of the
        config entry, read at each evaluation so a change applies without a reload. The latest
        activity is the last query of the network table, or the one read from the query log when the
        presence refresh is enabled, whichever is newer. A device without any is away.

        Returns:
            bool: True if the device has recent activity, False otherwise.

        """
        device = self._find_device()
        if not device:
            return False
        last_activity = self._last_activity(device)
        if last_activity is None:
            return False
        return datetime.now(UTC).timestamp() - last_activity <= get_consider_home(
            self.coordinator.config_entry.data if self.coordinator.config_entry is not None else None
        )

    async def async_added_to_hass(self) -> None:
        """Start listening to the presence coordinator, when there is one.

        The listener is removed with the entity. It is what makes the presence coordinator poll.

        """
        await super().async_added_to_hass()

        self._reported_connected = self.is_connected

        if self._presence is not None:
            self.async_on_remove(self._presence.async_add_listener(self._handle_presence_update))

    @callback
    def _handle_coordinator_update(self) -> None:
        """Write the state after a live refresh, and remember the connection state it holds."""
        self._reported_connected = self.is_connected
        super()._handle_coordinator_update()

    @callback
    def _handle_presence_update(self) -> None:
        """Re-evaluate the connection after a presence refresh, and write the state only when it changed."""
        connected = self.is_connected

        if connected != self._reported_connected:
            self._reported_connected = connected
            self.async_write_ha_state()

    @property
    def ip_address(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the most recently seen IP address from the network device data.

        Returns:
            str | None: The IP address if found, None otherwise.

        """
        self._find_device()
        return self._ip_address

    @property
    def mac_address(self) -> str:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the MAC address of the tracked device.

        Returns:
            str: The MAC address in lowercase colon-separated format.

        """
        return self._mac

    @property
    def hostname(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the hostname of the tracked device.

        Returns:
            str | None: The hostname from the network device data, or None if unknown.

        """
        self._find_device()
        return self._hostname

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return extra state attributes for the device tracker.

        Includes manufacturer, interface, query count, and timestamps from the
        network device data. IP, MAC, and hostname are surfaced by ScannerEntity.

        Returns:
            dict[str, Any] | None: A dictionary of extra attributes, or None if the device is not found in the current network data.

        """
        device = self._find_device()
        if not device:
            return None

        attrs: dict[str, Any] = {}
        if device.get("macVendor"):
            attrs["manufacturer"] = device["macVendor"]
        if device.get("interface"):
            attrs["interface"] = device["interface"]
        if device.get("numQueries"):
            attrs["num_queries"] = device["numQueries"]
        if device.get("firstSeen"):
            attrs["first_seen"] = datetime.fromtimestamp(device["firstSeen"], tz=UTC).isoformat()
        if device.get("lastQuery"):
            attrs["last_query"] = datetime.fromtimestamp(device["lastQuery"], tz=UTC).isoformat()

        return attrs
