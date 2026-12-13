## Entities & Services

A few entities are disabled by default. You have to enable them to display / use them.

Entity ids are built by Home Assistant as `<domain>.<device_name>_<entity_name>`: _<device_name>_ is the name of the Pi-hole device (the name of the service on a new installation), and _<entity_name>_ is the entity's name translated into your Home Assistant language. The ids below are the English ones. Installations created with an earlier version keep their old ids until **Recreate entity IDs** is used: see the [notice in the README](../README.md#pi-hole-v6-integration-for-home-assistant).

### Sensors

<img src="../img/entities-sensors.png" width="300">

<details>
  <summary>Display the sensors</summary>

#### - Ads blocked during the last 24 hours

**Entity id (English):** sensor.<device_name>\_ads_blocked_during_the_last_24_hours  
**Description:** Number of blocked queries during the last 24h.  
**Unit**: ads

#### - Ads percentage blocked during the last 24 hours

**Entity id (English):** sensor.<device_name>\_ads_percentage_blocked_during_the_last_24_hours  
**Description:** Percent of blocked queries during the last 24h.  
**Unit**: percentage

#### - Average number of DNS queries

**Entity id (English):** sensor.<device_name>\_average_number_of_dns_queries  
**Description:** Average number of DNS queries per minute.  
**Unit**: queries/minute

#### - Configured clients

**Entity id (English):** sensor.<device_name>\_configured_clients  
**Description:** Total number of configured clients.  
**Unit**: clients  
**Attributes:** Information about the configured clients.

```json
{
  "clients": [
    {
      "client": "192.168.31.172",
      "name": "macbook-air-bastien-m3.local",
      "comment": "Macbook Air Bastien 5Ghz",
      "groups": [8],
      "id": 7
    },
    {
      "client": "192.168.31.196",
      "name": "desktop-bastien.local",
      "comment": "MSI Desktop Bastien",
      "groups": [18],
      "id": 62
    },
    {
      "client": "192.168.31.171",
      "name": "macbook-air-bastien-m3.local",
      "comment": "Macbook Air Bastien 2.4Ghz",
      "groups": [8],
      "id": 109
    }
  ]
}
```

#### - Active DHCP leases

**Entity id (English):** sensor.<device_name>\_active_dhcp_leases  
**Description:** Total number of active DHCP leases.  
**Unit**: leases  
**Attributes:** Information about the active DHCP leases.

```json
{
  "leases": [
    {
      "expires": 1675671991,
      "name": "raspberrypi",
      "hwaddr": "00:00:00:00:00:00",
      "ip": "192.168.31.171",
      "clientid": "00:00:00:00:00:00"
    },
    {
      "expires": 1675671991,
      "name": "laptop",
      "hwaddr": "00:00:00:00:00:00",
      "ip": "192.168.31.145",
      "clientid": "00:00:00:00:00:00"
    }
  ]
}
```

#### - DNS queries cached

**Entity id (English):** sensor.<device_name>\_dns_queries_cached  
**Description:** Number of queries replied to from cache or local configuration.  
**Unit**: queries

#### - DNS queries during the last 24 hours

**Entity id (English):** sensor.<device_name>\_dns_queries_during_the_last_24_hours  
**Description:** Total number of queries during the last 24h.  
**Unit**: queries

#### - DNS queries forwarded

**Entity id (English):** sensor.<device_name>\_dns_queries_forwarded  
**Description:** Number of queries that have been forwarded.  
**Unit**: queries

#### - DNS unique clients

**Entity id (English):** sensor.<device_name>\_dns_unique_clients  
**Description:** Number of active clients (seen in the last 24h).  
**Unit**: clients

#### - DNS unique domains

**Entity id (English):** sensor.<device_name>\_dns_unique_domains  
**Description:** Number of unique domains FTL knows.  
**Unit**: domains

#### - Domains blocked

**Entity id (English):** sensor.<device_name>\_domains_blocked  
**Description:** Number of domain on your Pi-hole's gravity.  
**Unit**: domains

#### - FTL diagnosis messages count

**Entity id (English):** sensor.<device_name>\_ftl_diagnosis_messages_count  
**Description:** Total number of Pi-hole diagnosis messages.  
**Unit**: messages  
**Attributes:** Information about the FTL diagnosis messages.

```json
{
  "messages": [
    {
      "id": 4161,
      "timestamp": 1754172958,
      "type": "LIST",
      "plain": "List with ID 2 (https://mirror1.malwaredomains.com/files/justdomains) was inaccessible during last gravity run"
    }
  ],
  "status": "OK: Messages fetched successfull"
}
```

#### - Remaining until blocking mode

**Entity id (English):** sensor.<device_name>\_remaining_until_blocking_mode  
**Description:** Remaining seconds until blocking mode is automatically changed.  
**Unit**: seconds

_This entity generates frequent and unnecessary data. To improve performance and reduce database size, exclude it from the recorder by adding it to the `recorder.exclude list` in your `configuration.yaml`._

#### - Seen clients

**Entity id (English):** sensor.<device_name>\_seen_clients  
**Description:** Total number of clients seen by FTL.  
**Unit**: clients

#### - Status

**Entity id (English):** binary_sensor.<device_name>\_status  
**Description:** Blocking status  
**Attributes:** Information about the Pi-hole instance.

```json
{
  "URL instance": "http://pihole.local:8088/admin",
  "Core version": "v6.1.4",
  "Docker version": "2025.07.1",
  "FTL version": "v6.2.3",
  "Web interface version": "v6.2.1"
}
```

</details>

### Actions via buttons

Please refer to the Pi-hole documentation to understand the meaning of each of these actions.

<img src="../img/entities-buttons.png" width="300">

> [!NOTE]
> The '**Permit destructive actions via API**' option must be enabled in the Pi-hole options to perform the following actions:
>
> - `Flush the network table`
> - `Flush the DNS logs`
> - `Restart pihole-FTL`

<details>
  <summary>Display the actions via buttons</summary>

#### - Flush the DNS logs

**Entity id (English):** button.<device_name>\_flush_the_dns_logs

#### - Flush the network table

**Entity id (English):** button.<device_name>\_flush_the_network_table

#### - Purge FTL diagnosis messages

**Entity id (English):** button.<device_name>\_purge_ftl_diagnosis_messages

#### - Refresh data

**Entity id (English):** button.<device_name>\_refresh_data  
**Description:** Action to force the refresh of Pi-hole information in Home Assistant.

#### - Restart pihole-FTL

**Entity id (English):** button.<device_name>\_restart_pihole_ftl

#### - Run gravity

**Entity id (English):** button.<device_name>\_run_gravity

</details>

### Switches

<img src="../img/entities-switches.png" width="300">

<details>
  <summary>Display the switches</summary>

#### - Global switch

**Entity id (English):** switch.<device_name>  
**Description:** Switch to active or disable the ads blocking at Pi-hole instance level.

The switch takes the name of the Pi-hole device.

```json
{
  "until_date": "2025-08-07T00:29:58.760494+02:00",
  "remaining_seconds": 26
}
```

The attributes `until_date` and `remaining_seconds` are existing only if the ads blocking is deactivated.

#### - Group switch (one switch per group)

A new switch is created for each group in order to control it specifically.
The switches name is depending on the name of the group.

**Entity id (English):** switch.<device_name>\_group\_<group_name>  
**Description:** Switch to active or disable the ads blocking at group level.  
**Attributes:** Information about the group, as well as the list of clients associated with the group.

```json
{
  "info": {
    "name": "[single] Phone Bastien",
    "id": 14,
    "comment": null
  },
  "clients": [
    {
      "client": "192.168.31.189",
      "id": 72,
      "name": "phone-bastien.local"
    }
  ],
  "until_date": "2025-08-07T00:29:58.760494+02:00",
  "remaining_seconds": 26
}
```

The attributes `until_date` and `remaining_seconds` are existing only if the ads blocking is deactivated.

</details>

### Updates

<img src="../img/entities-updates.png" width="300">

<details>
  <summary>Display the updates</summary>

#### - Core update

**Entity id (English):** update.<device_name>\_core_update

#### - Docker update

**Entity id (English):** update.<device_name>\_docker_update

#### - FTL update

**Entity id (English):** update.<device_name>\_ftl_update

#### - Web Interface update

**Entity id (English):** update.<device_name>\_web_interface_update

</details>

### Device Trackers

<img src="../img/entities-device-trackers.png" width="300">

<details>
  <summary>Display the device trackers</summary>

<br>Network device tracking is **disabled by default**. It can be enabled from the integration options. See the [network device tracking guide](guide-network-device-tracking.md) for details.

#### - Network device

**Entity id (English):** `device_tracker.<network_device_name>`  
**Note:** the id follows the name of the network device (its host name, or its MAC address when it has none). Trackers created with an earlier version keep `device_tracker.<service_name>_<mac_address>` until **Recreate entity IDs** is used.  
**Description:** Presence of a network device known to Pi-hole. Reports `home` if the device made a DNS query within the away delay (240 seconds by default, see the [network device tracking guide](guide-network-device-tracking.md#away-delay)), according to the network table or, when the [presence refresh](guide-network-device-tracking.md#faster-arrival-detection) is enabled, to the query log. Reports `not_home` otherwise.  
**Attributes:** Information about the network device.

```json
{
  "ip": "192.168.31.172",
  "mac": "ip-192.168.31.172",
  "host_name": "macbook-air-bastien-m3.local",
  "interface": "eth0",
  "num_queries": 3027453,
  "first_seen": "2025-02-18T23:19:00+00:00",
  "last_query": "2026-07-05T14:17:27+00:00"
}
```

</details>

### Diagnostic Sensors

<img src="../img/entities-diagnostic-sensors.png" width="300">

<details>
  <summary>Display the diagnostic sensors</summary>

#### - Active sessions

**Entity id (English):** sensor.<device_name>\_active_sessions  
**Description:** Total number of auth sessions.  
**Unit**: sessions  
**Attributes:** Information about the active sessions.

```json
{
  "sessions": [
    {
      "id": 0,
      "current_session": true,
      "valid": true,
      "login_at": 1754179116,
      "last_active": 1754179117,
      "valid_until": 1754180917,
      "remote_addr": "172.19.0.1",
      "user_agent": "HomeAssistant/2025.7.4 aiohttp/3.12.14 Python/3.13",
      "app": false,
      "cli": false
    }
  ]
}
```

#### - Account access

**Entity id (English):** sensor.<device_name>\_account_access  
**Description:** Kind of access of the account used by the integration, deduced from `GET /auth/sessions`.  
**Values:**

- `main_password`: the sessions can be listed and the current session is not an application one.
- `app_sudo`: the sessions can be listed and the current session is an application one (`webserver.api.app_sudo` enabled).
- `app_no_sudo`: Pi-hole refuses (403) to list the sessions and its message mentions `app_sudo`.
- `restricted`: Pi-hole refuses (403) to list the sessions for another reason.

The state is `unknown` until the first refresh, or if the current session is not found in the list. When the sessions cannot be listed, the "Active sessions" sensor is `unknown` too.

#### - CPU temperature

**Entity id (English):** sensor.<device_name>\_cpu_temperature  
**Description:** Temperature of the CPU of the machine hosting Pi-hole, as reported by Pi-hole (no additional request).  
**Unit**: °C  
**Attributes:** The hot limit reported by Pi-hole, and the unit it uses.

```json
{
  "hot_limit": 60.0,
  "unit": "C"
}
```

The state is always in °C: if Pi-hole is configured to report °F or K, the value is converted. It is `unknown` when Pi-hole finds no CPU probe (Docker without access to `/sys`, virtual machine, unsupported hardware).

#### - CPU usage

**Entity id (English):** sensor.<device_name>\_cpu_usage  
**Description:** Amount of processing power utilized by the Pi-hole instance.  
**Unit**: percentage  
**Attributes:** Information about the CPU usage.

```json
{
  "nprocs": 4,
  "%cpu": 39.6721305847168,
  "load": {
    "raw": [1.29833984375, 0.95849609375, 0.767578125],
    "percent": [32.45849609375, 23.96240234375, 19.189453125]
  }
}
```

#### - Latest data refresh

**Entity id (English):** sensor.<device_name>\_latest_data_refresh  
**Description:** Last data update from the Pi-hole API.  
**Unit**: date  
**Attributes**: `live_data_refresh`, `stats_data_refresh` and `presence_data_refresh` (last refresh of each coordinator; the presence one stays empty while that coordinator has not read the query log). The state is the most recent of the three, and the sensor is written on each refresh of any of them.

_This entity generates frequent and unnecessary data. To improve performance and reduce database size, exclude it from the recorder by adding it to the recorder.exclude list in your configuration.yaml._

#### - Memory usage

**Entity id (English):** sensor.<device_name>\_memory_usage  
**Description:** Amount of memory utilized by the Pi-hole instance.  
**Unit**: percentage  
**Attributes:** Information about the memory usage.

```json
{
  "ram": {
    "total": 7962996,
    "free": 192828,
    "used": 4743964,
    "available": 2837180,
    "%used": 59.57511469301253
  },
  "swap": {
    "total": 999420,
    "free": 930556,
    "used": 68864,
    "%used": 6.89039642992936
  }
}
```

</details>

#### - Privacy level

**Entity id (English):** sensor.<device_name>\_privacy_level  
**Description:** Privacy level set in Pi-hole (Settings → Privacy).  
**Values:**

- `show_everything`: every domain and every client is recorded.
- `hide_domains`: the domains are recorded as `hidden`, the clients are kept.
- `hide_domains_and_clients`: the domains are `hidden` and every client is recorded as `0.0.0.0`.
- `anonymous`: almost nothing is recorded.

The state is `unknown` until the first refresh, or when the account is not allowed to read the configuration of Pi-hole. The faster arrival detection of the device trackers needs one of the first two values.

### Services

<img src="../img/services.png" width="300">

<details>
  <summary>Display the services</summary>

#### - Disable blocking

**Name:** pi_hole_v6.disable  
**Description:** Disables configured Pi-hole for an amount of time.  
**Action:**

```yaml
action: pi_hole_v6.disable
data:
  duration: "00:05:15"
target:
  entity_id:
    - switch.<device\_name>_group_single_xiaomi_mipad_6
```

> The duration is optional.  
> Adapt the entity ids to the ones of your installation.  
> Temporary deactivation of blocking works with the global switch (via native Pi-hole feature) or group switches (via Pi-hole V6 Integration).

#### - Enable blocking

**Name:** pi_hole_v6.enable  
**Description:** Enables configured Pi-hole.  
**Action:**

```yaml
action: pi_hole_v6.enable
target:
  entity_id:
    - switch.pi_hole
    - switch.<device\_name>_group_single_xiaomi_mi_tv_box
data: {}
```

> Adapt the entity ids to the ones of your installation.

</details>
