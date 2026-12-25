# Pi-hole V6 Integration for Home Assistant

[![Maintenair : bastgau](https://img.shields.io/badge/maintener-bastgau-orange?logo=github&logoColor=%23959da5&labelColor=%232d333a)](https://github.com/bastgau)
[![Made with Python](https://img.shields.io/badge/Made_with-Python-blue?style=flat&logo=python&logoColor=%23959da5&labelColor=%232d333a)](https://www.python.org/)
[![Made for Home Assistant](https://img.shields.io/badge/Made_for-Homeassistant-blue?style=flat&logo=homeassistant&logoColor=%23959da5&labelColor=%232d333a)](https://www.home-assistant.io/)
[![GitHub Release](https://img.shields.io/github/v/release/bastgau/ha-pi-hole-v6?logo=github&logoColor=%23959da5&labelColor=%232d333a&color=%230e80c0)](https://github.com/bastgau/ha-pi-hole-v6/releases)
[![HACS validation](https://github.com/bastgau/ha-pi-hole-v6/actions/workflows/validate-for-hacs.yml/badge.svg)](https://github.com/bastgau/ha-pi-hole-v6/actions/workflows/validate-for-hacs.yml)
[![HASSFEST validation](https://github.com/bastgau/ha-pi-hole-v6/actions/workflows/validate-with-hassfest.yml/badge.svg)](https://github.com/bastgau/ha-pi-hole-v6/actions/workflows/validate-with-hassfest.yml)

<p align="center" width="192">
    <img src="https://raw.githubusercontent.com/bastgau/ha-pi-hole-v6/refs/heads/main/custom_components/pi_hole_v6/brand/icon.png">
</p>

Original component : [Pi-hole](https://www.home-assistant.io/integrations/pi_hole/)

> The Pi-hole integration allows you to retrieve statistics and interact with a Pi-hole system.

> [!IMPORTANT]
> **Entity ids follow Home Assistant's naming since v1.26.0.**
> The integration no longer forces its own entity ids. As in core integrations, Home Assistant builds them from the area (when "Recreate entity IDs" is used), the device name and the entity's name, translated into your Home Assistant language when Home Assistant supports native entity ids for it.
>
> - **Already installed?** Nothing changes: your ids, history and automations are kept.
> - **Want ids that include the area and your device name?** Open the Pi-hole device (or select entities in Settings > Devices & services > Entities) and use **Recreate entity IDs**. History and statistics are kept. Then check the automations, scripts and dashboards that use the old ids.
> - **New installation, new group or new network device?** Ids follow the new naming at once, for example `sensor.pi_hole_cpu_usage` (was `sensor.pi_hole_cpu_use`) and `device_tracker.my_phone` (was `device_tracker.pi_hole_aa_bb_cc_dd_ee_ff`). The [entity list](docs/guide-explained-entities.md) gives the English ids.

## Description

Due to major changes in the Pi-hole API, the native integration with Home Assistant was no longer functional for several months in 2025, until August 2025.

The 'Pi-hole V6 Integration' added compatibility with the new API in Home Assistant. This integration aimed to restore compatibility and provide Pi-hole management directly from Home Assistant.

> [!NOTE]
> **Today, this integration remains active and not only restores full functionality but also offers additional and complementary features to the native integration. Users can now enjoy enhanced capabilities and a seamless experience when managing Pi-hole through Home Assistant.**

## Features

- Monitor Pi-hole status.
- Enable/Disable Pi-hole via Home Assistant.
- Retrieve filtering statistics.
- Compatibility with the Pi-hole V6 API.

The following sensors are currently implemented :

<p align="center" width="100%">
    <img src="https://raw.githubusercontent.com/bastgau/ha-pi-hole-v6/main/img/entities-overview.png" width="800">
</p>

A complete list with explanations is available on this [page](docs/guide-explained-entities.md).

## Translation

The integration is currently translated in few langages :

- Arabic (thanks [@A-AL-ANAZI](https://github.com/A-AL-ANAZI))
- Basque (thanks [@jokinzengotita](https://github.com/jokinzengotita))
- Czech (thanks [@kukulich](https://github.com/kukulich))
- Dutch (thanks [@jverlaan](https://github.com/jverlaan))
- English
- French
- German (thanks Christian)
- Greek (thanks [@ChriZathens](https://github.com/ChriZathens))
- Norwegian (thanks [@emigrating](https://github.com/emigrating))
- Polish (thanks [@jacksonafide](https://github.com/jacksonafide))
- Russian (thanks [@ProFiLeR4100](https://github.com/ProFiLeR4100))
- Portuguese (Brazil) (thanks [@tangobones](https://github.com/tangobones))
- Slovak (thanks [@milandzuris](https://github.com/milandzuris))
- Spanish (thanks [@dmbuil](https://github.com/dmbuil) and [@jokinzengotita](https://github.com/jokinzengotita))
- Swedish (thanks [@aleexolsson](https://github.com/aleexolsson))
- Turkish (thanks [@habil](https://github.com/habil))
- Ukrainian (thanks [@ProFiLeR4100](https://github.com/ProFiLeR4100))

## Installation

### Installation via HACS

1. Add this repository as a custom repository to HACS:

[![Add Repository](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bastgau&repository=ha-pi-hole-v6&category=Integration)

2. Use HACS to install the integration.
3. Restart Home Assistant.
4. Set up the integration using the UI:

[![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pi_hole_v6)

### Manual Installation

1. Download the integration files from the GitHub repository.
2. Place the integration folder in the custom_components directory of Home Assistant.
3. Restart Home Assistant.
4. Set up the integration using the UI:

[![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pi_hole_v6)

### Supported Home Assistant versions

Each release declares the minimum Home Assistant version it needs (the `homeassistant` key of `hacs.json`). If your Home Assistant is older than what the latest release requires, install the most recent release listed for your version.

| Release            | Minimum Home Assistant |
| ------------------ | ---------------------- |
| v1.24.0 and later  | 2026.11.0              |
| v1.22.1 to v1.23.0 | 2026.10.0              |
| v1.7.1 to v1.21.0  | 2025.3.0               |
| v1.0.0 to v1.7.0   | 2025.2.0               |

## Pi-hole Card

After installing this integration, you can enhance your Home Assistant setup with the `Pi-hole Card`.

This lovelace card offers a comprehensive and user-friendly dashboard designed specifically for managing and monitoring your Pi-hole DNS ad blocker. It provides real-time statistics and intuitive controls, all presented in a visually appealing interface that aligns with Pi-hole's design aesthetics.

The card is developed by [@warmfire540](https://github.com/warmfire540).  
The installation instructions are available on the repository: [homeassistant-extras / pi-hole-card](https://github.com/homeassistant-extras/pi-hole-card/).

<p align="center" width="100%">
    <img src="https://raw.githubusercontent.com/bastgau/ha-pi-hole-v6/main/img/pihole-card.png" width="300">
</p>

## Debugging

It is possible to show the info and debug logs for the Pi-hole V6 integration, to do this you need to enable logging in the configuration.yaml, example below:

```
logger:
  default: warning
  logs:
    # Log for Pi-hole V6 integation
    custom_components.pi_hole_v6: debug
```

Logs do not remove sensitive information so careful what you share, check what you are about to share and blank identifying information.

## Frequently Asked Questions

### How do I configure the refresh frequency?

By default, the blocking status, the switches, the network device trackers and the client counters are updated every 2 minutes, and the cumulative statistics (blocked and total queries, unique domains, FTL messages, version checks) every 5 minutes. Both frequencies are configurable, as explained on the following [page](docs/guide-configuring-refresh.md).

### Need more (noobs) information to install/configure the integration?

Some additional information is available if you encounter any problems while adding a new service on this [page](docs/guide-additional-config-information.md).

### How do I change the address, the password or the certificate settings?

Use **Reconfigure** from the menu (⋮) of the service: entities, history and automations are kept, as explained on this [page](docs/guide-additional-config-information.md#change-the-address-password-or-certificate-settings). If the certificate of your Pi-hole changed, Reconfigure is also where you confirm the new one.

### Need to implement Pi-hole Controls in your dashboard?

A quick example to integrate controls in a dashboard is available on this [page](docs/guide-group-blocking.md).

### Need to optimize your Home Assistant database?

A useful tip to exclude unnecessary sensors from the Recorder is available on this [page](docs/guide-database-optimization.md).

### How do I track network devices?

Network device tracking, filtering, and manual removal are explained on this [page](docs/guide-network-device-tracking.md).

### Advantages of using the integration compared to the Core one?

I listed the implemented features in the **HA Pi-hole V6 Integration** and the **Core Integration**.

#### Compatibility

| Compatibility                                  | Pi-hole V6 Integration | Core Integration |
| ---------------------------------------------- | :--------------------: | :--------------: |
| Pi-hole v5 (Latest release: December 29, 2024) |           ❌           |        ✅        |
| Pi-hole v6 (current version)                   |           ✅           |        ✅        |

#### Features

| Category       | Entity Type                                                                                                                                                                                                                                                                        | Pi-hole V6 Integration | Core Integration |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------: | :--------------: |
| Binary Sensor  | [Status](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--status)                                                                                                                                                                          |           ✅           |        ✅        |
| Button         | [Flush the DNS logs](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--flush-the-dns-logs)                                                                                                                                                  |           ✅           |        ❌        |
|                | [Flush the network table](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--flush-the-network-table)                                                                                                                                        |           ✅           |        ❌        |
|                | [Purge FTL diagnosis messages](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--purge-ftl-diagnosis-messages)                                                                                                                              |           ✅           |        ❌        |
|                | [Refresh data](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--refresh-data)                                                                                                                                                              |           ✅           |        ❌        |
|                | [Restart pihole-FTL](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--restart-pihole-ftl)                                                                                                                                                  |           ✅           |        ❌        |
|                | [Run gravity](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--run-gravity)                                                                                                                                                                |           ✅           |        ❌        |
| Device Tracker | [Network device](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--network-device) (disabled by default, filterable)                                                                                                                        |        ✅ + ℹ️         |        ❌        |
| Sensor         | [Active DHCP leases](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--active-dhcp-leases)                                                                                                                                                  |        ✅ + ℹ️         |        ❌        |
|                | [Active sessions](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--active-sessions)                                                                                                                                                        |        ✅ + ℹ️         |        ❌        |
|                | [Ads blocked during the last 24 hours](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--ads-blocked-during-the-last-24-hours)                                                                                                              |           ✅           |        ✅        |
|                | [Ads percentage blocked during the last 24h](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--ads-percentage-blocked-during-the-last-24-hours)                                                                                             |           ✅           |        ✅        |
|                | [Average number of DNS queries (queries/min)](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--average-number-of-dns-queries)                                                                                                              |           ✅           |        ❌        |
|                | [Configured clients](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--configured-clients)                                                                                                                                                  |        ✅ + ℹ️         |        ❌        |
|                | [CPU temperature](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--cpu-temperature)                                                                                                                                                        |           ✅           |        ❌        |
|                | [CPU usage](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--cpu-usage)                                                                                                                                                                    |        ✅ + ℹ️         |        ❌        |
|                | [DNS queries cached](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--dns-queries-cached)                                                                                                                                                  |           ✅           |        ✅        |
|                | [DNS queries during the last 24 hours](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--dns-queries-during-the-last-24-hours)                                                                                                              |           ✅           |        ✅        |
|                | [DNS queries forwarded](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--dns-queries-forwarded)                                                                                                                                            |           ✅           |        ✅        |
|                | [DNS unique clients](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--dns-unique-clients)                                                                                                                                                  |           ✅           |        ✅        |
|                | [DNS unique domains](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--dns-unique-domains)                                                                                                                                                  |           ✅           |        ✅        |
|                | [Domains blocked](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--domains-blocked)                                                                                                                                                        |           ✅           |        ✅        |
|                | [FTL diagnosis messages count](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--ftl-diagnosis-messages-count)                                                                                                                              |        ✅ + ℹ️         |        ❌        |
|                | [Latest data refresh](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--latest-data-refresh)                                                                                                                                                |           ✅           |        ❌        |
|                | [Memory usage](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--memory-usage)                                                                                                                                                              |           ✅           |        ❌        |
|                | [Privacy level](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--privacy-level)                                                                                                                                                            |           ✅           |        ❌        |
|                | [Remaining until blocking mode](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--remaining-until-blocking-mode)                                                                                                                            |        ✅ + 🕜         |        ❌        |
|                | [Seen clients](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--seen-clients)                                                                                                                                                              |           ✅           |        ✅        |
| Switch         | [Global](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--global-switch)                                                                                                                                                                   |           ✅           |        ✅        |
|                | [Group](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--group-switch-one-switch-per-group) {group_name}                                                                                                                                   |      ✅ + ℹ️ + 🕜      |        ❌        |
| Update         | [Core update](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--core-update)                                                                                                                                                                |           ✅           |        ✅        |
|                | [Docker update](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--docker-update)                                                                                                                                                            |           ✅           |        ❌        |
|                | [FTL update](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--ftl-update)                                                                                                                                                                  |           ✅           |        ✅        |
|                | [Web interface update](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--web-interface-update)                                                                                                                                              |           ✅           |        ✅        |
| Services       | [Disable](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--disable-blocking) / [Enable](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--enable-blocking) Global (with duration field)             |           ✅           |        ✅        |
|                | [Disable](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--disable-blocking) / [Enable](https://github.com/bastgau/ha-pi-hole-v6/blob/develop/docs/guide-explained-entities.md#--enable-blocking) Group {group_name} (with duration field) |           ✅           |        ❌        |

✅ : Implemented  
❌ : Not Implemented  
🕜 : Countdown  
ℹ️ : Data in attributes

> [!NOTE]
> I hope you will continue to use or install the **Pi-hole V6 Integration**. 😃

## Support & Contributions

If you encounter any issues or wish to contribute to improving this integration, feel free to open an issue or a pull request on the GitHub repository.

[!["Buy Me A Coffee"](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/bastgau)

Enjoy!
