# Entity ids that follow "Recreate entity IDs" (issue #261)

Status: design, for the branch `fix/entity-id-regeneration`. Home Assistant source read: 2026.11.2 (the pin; the minimum in `hacs.json` is 2026.11.0). Revised on 2026-12-13 after the maintainer decision recorded in 4.1.

Legend: **[src]** checked in the Home Assistant or integration source, **[sim]** observed in scratch simulations, not kept in the repository, **[calc]** `slugify` of a name read in a shipped translation file, computed by hand (one value, `cpu_usage`, is also **[sim]**), **[inf]** inferred and not yet checked by a test.

## 1. Problem

With two entries whose devices are renamed "Pi-hole (Pi4)" / "Pi-hole (Un)" and placed in the area "Serverraum", "Recreate entity IDs" gives `switch.serverraum_pi_hole_pi4` for the main switch, but every other entity keeps `sensor.pi_hole_cpu_use`, `sensor.pi_hole_cpu_use_2`, etc. The user expects ids built from the area and the device name, with the same unique id, history and statistics.

### Root cause

- Every entity class except the main switch sets `self.entity_id = create_entity_id_name(f"<domain>.{name}_{key}")` in `__init__` (`sensor.py:340`, `button.py:133`, `binary_sensor.py:113`, `update.py:148`, `switch.py:342` for `PiHoleV6Group`, `device_tracker.py:484`) **[src]**.
- A pre-set `entity.entity_id` becomes `internal_integration_suggested_object_id` (`helpers/entity_platform.py:1019-1039`). `_async_derive_object_ids` then stores it as the registry's `suggested_object_id`, not as `object_id_base` (`entity_platform.py:1406-1428`). **[src]**
- `_async_generate_entity_id`, which both creation and `async_regenerate_entity_id` use, passes `suggested_object_id` as `overridden_name`. In `_async_get_full_entity_name` that name is returned as is, before any area / parent device / device prefix is applied (`entity_registry.py:550-551`, `1518-1598`). `object_id_base`, on the other hand, is the ENTITY part, and the AREA, PARENT_DEVICE and DEVICE parts (or the parts the user chose in `entity_id_parts`) are prefixed to it. **[src]**
- The frontend's "Recreate entity IDs" calls `config/entity_registry/get_automatic_entity_ids`, which calls `async_regenerate_entity_id` (`components/config/entity_registry.py:332-359`). **[src]**

So the integration fixes the whole object id, and Home Assistant correctly refuses to add the area or the device to it.

## 2. Goal and scope

In scope:

- Every entity class of every platform: sensor (including `PiHoleV6UnrecordedSensor`), button, binary sensor, update, group switch, main switch, device tracker. None sets `self.entity_id`, none overrides `suggested_object_id`: Home Assistant derives every id, like core integrations.
- The main switch moves to `has_entity_name = True` with `_attr_name = None` (quality scale rule `has-entity-name`, see 4.3).
- Removing `helper.create_entity_id_name`.
- Tests, documentation (with a notice at the top of the README), release notes.
- Fixing the Greek group placeholder (see 11), because it now sits on the path that names entities.
- Renaming the Norwegian translation file, which Home Assistant never loaded (see 6 and 11).

Out of scope:

- Unique ids, the config entry shape (no `VERSION`/`MINOR_VERSION` change), and the wording of the translations beyond the Greek placeholder and the names completed in 6. Displayed names change in four cases only: the main switch of a renamed device (4.3), the Norwegian names, now loaded (6), the names completed in 12 languages (6), and the Greek group names, now complete (11).
- Renaming existing entity ids automatically. Only the user's "Recreate entity IDs" renames them.
- The device-tracker device model (it stays a plain device linked through `via_device`, see 4.4).
- Restoring today's fresh-install ids. They change for 19 server-device entities and for every tracker (see 5); this is accepted.

## 3. Approach

Stop setting `self.entity_id`, and override nothing. With `has_entity_name = True`, `Entity.suggested_object_id` (`helpers/entity.py:789-810`) returns the entity's name computed from its `translation_key` in the **object-id language**, and `_async_derive_object_ids` stores it as `object_id_base` (`is_base = True`) **[src]**. Home Assistant then prefixes the device name (and the area, when there is one) at creation and at regeneration **[src]**. This is what nearly all of core does: in 2026.11.2 only `tesla_wall_connector` and `aosmith` override `suggested_object_id` **[src]**.

The object-id language is `hass.config.language` when it is in `generated/languages.py` `NATIVE_ENTITY_IDS`, otherwise English (`EntityPlatform.async_load_translations`, `entity_platform.py:228-260`) **[src]**. Missing keys fall back to English (`helpers/translation.py:231-292`) **[src]**. Consequences:

- Fresh ids come from the **translated name**, not from the description key: 19 of the 32 server-device ids change in English (table in 5).
- Fresh ids follow the user's language when it is native and the integration ships it (see 6).
- `object_id_base` only feeds the entity id; friendly names and aliases come from `original_name` (`entity_registry.py:663-682`) **[src]**. This approach does not change displayed names, except the main switch's when the device was renamed (4.3).

`suggested_object_id` uses the object-id translations only when the class does **not** override `name`; otherwise it returns `self.name` (`entity.py:797-808`) **[src]**. Two classes override `name` today: the main switch (removed by 4.3) and the device tracker (returns `None`, so the base is `None` either way).

Rejected alternative, recorded for history: override `suggested_object_id` to return the untranslated key (the earlier 4.1 decision). It kept today's fresh ids but departed from core; superseded by the maintainer on 2026-12-13.

## 4. Changes per class

| Class                                        | Change                                                                          | Registry `object_id_base` (English) |
| -------------------------------------------- | ------------------------------------------------------------------------------- | ----------------------------------- |
| `PiHoleV6Sensor`, `PiHoleV6UnrecordedSensor` | remove `raw_name` / `self.entity_id`                                            | translated name, e.g. `CPU usage`   |
| `PiHoleV6Button`                             | same                                                                            | e.g. `Run gravity`                  |
| `PiHoleV6BinarySensor`                       | same                                                                            | `Status`                            |
| `PiHoleV6UpdateEntity`                       | same (also the unused local `name`)                                             | e.g. `Core update`                  |
| `PiHoleV6Group`                              | same                                                                            | `Group <group name>`                |
| `PiHoleV6Switch` (main)                      | `has_entity_name = True`, `_attr_name = None`, remove the `name` property (4.3) | `None` (was `Pi-hole`)              |
| `PiHoleV6DeviceTracker`                      | remove `self.entity_id` and the local `name`/`raw_name`                         | `None`                              |

Remove the `entity_id (str)` entries from the class docstrings, the `create_entity_id_name` imports, and `helper.create_entity_id_name` with the then-unused `slugify` import of `helper.py` (no other caller, no test references it) **[src]**.

### 4.1 Server-device entities

**Decision (maintainer, 2026-12-13), superseding the earlier "keep the untranslated key": follow the core rule on all platforms.** No entity sets `self.entity_id`, none overrides `suggested_object_id`; Home Assistant derives every id from the device name and the translated entity name.

Checked for Home Assistant's default **[src]** (descriptions and `translations/en.json`):

- Every sensor (21), button (6), binary sensor (1) and update (4) description has a `translation_key`, and `en.json` has a `name` for each. No entity of these platforms relies on a device-class default name: `_default_to_device_class_name` is `False` for them, and the `translation_key` wins anyway (`entity.py:768-787`).
- No class sets `_attr_name` except what 4.3 adds, and no entity description sets `name`.
- The device name is `coordinator.name` (the entry name; reconfigure keeps it, `config_flow.py:319`). A second entry with the same name gets `_2` on every id **[sim]** for sensors, **[inf]** elsewhere (same code path).

### 4.2 Group switch placeholder

`async_setup_entry` builds each group's description with `translation_key="group"` and `translation_placeholders={"group_name": group["name"]}` (`switch.py:75-81`); the class sets only `_attr_translation_key`, so `Entity.translation_placeholders` reads the description's placeholders (`entity.py:989-995`) **[src]**. `_name_internal` substitutes them into the object-id translation (`entity.py:770-775`), so the base is `Group Kids` and the id `switch.pi_hole_group_kids`, not `group_group_name` **[src]**. It is identical to today's id for any group name, since `slugify("Group Kids Room")` and the old `slugify("pi_hole_group_kids room")` both end in `group_kids_room` **[calc]**. In French it becomes `switch.pi_hole_groupe_kids` (6).

### 4.3 Main switch

Today: `has_entity_name = False` and a `name` property returning the entry name; registry `object_id_base = "Pi-hole"`.

**Recommendation: `has_entity_name = True`, `_attr_name = None`, delete the `name` property.** That is the `has-entity-name` rule's pattern for the main feature of a device (developers.home-assistant.io, quality scale rule `has-entity-name`). Results **[src]**:

- `_name_internal` returns `_attr_name` (`None`) first, so `suggested_object_id` is `None`, `object_id_base` is `None`, and the id is the device name alone: `switch.pi_hole` on a fresh install, as today. After regeneration: `switch.serverraum_pi_hole_pi4`.
- The friendly name becomes the device name. It is "Pi-hole" (the entry name) as today, unless the user renamed the device: it then follows the device name, like every other entity of the device.
- Keep `self._name` for the internal keys (`f"{self._name}_sensor/global"`) and use it, not `self.name`, in the `_LOGGER.debug` of `async_service_enable` (`switch.py:275`), which would otherwise log `None`. Same at `switch.py:413` for the group (there `self.name` stays valid, but `self.group_name` is clearer).

The earlier observation that the old main switch already regenerated to `switch.serverraum_pi_hole_pi4` **[sim]** does not match a reading of `_async_get_full_entity_name` (with `has_entity_name = False` and base `Pi-hole`, the prefix strip fails against "Pi-hole (Pi4)" and `_pi_hole` should be appended) **[inf]**. The recommendation makes the question moot; test 3 pins the new result.

### 4.4 Device tracker

Facts **[src]**:

- The tracker belongs to its own network-client device, created with `connections={(mac, …)}` and `via_device_id=<Pi-hole server device>`. That is a plain `DeviceEntry`. A `ChildDeviceEntry` is only created through `async_get_or_create_child(…, parent_device_id=…)` (`device_registry.py:847`, `2895-2925`). So:
  - the PARENT_DEVICE part never applies: no Pi-hole name in the generated id (`entity_registry.py:564-580`);
  - the client device does **not** inherit the Pi-hole device's area: only a `ChildDeviceEntry` inherits its parent's area (`device_registry.py:4987-5002`). The area appears only if the user puts the client device in an area.
- `PiHoleV6DeviceTracker.name` returns `None` (the entity is the main entity of its device), so the base is `None` and the id is the device name alone. It does not depend on the language.
- `ScannerEntity.unique_id` returns the MAC (`components/device_tracker/entity.py:572-576`), overriding the `_attr_unique_id` the class sets. The registry key `(device_tracker, pi_hole_v6, mac)` is therefore global: two entries can never both have a tracker for the same MAC (the second one is refused, "does not generate unique IDs", today's behaviour).
- The device is found by its MAC connection, so it is shared with any other integration (router, UniFi, Fritz…) that tracks the same physical device.

**Decision (maintainer, 2026-12-13), unchanged: option B, Home Assistant's default, as core does** (`unifi`, `fritz`, `nmap_tracker`, `vodafone_station`, `tplink_omada`, `mikrotik`, `asuswrt`, `huawei_lte`, `keenetic_ndms2`, `ruckus_unleashed`, `ubus`, `netgear` never set `entity_id` nor override `suggested_object_id` **[src]**).

| Device                                          | Today (forced)                             | New                                            |
| ----------------------------------------------- | ------------------------------------------ | ---------------------------------------------- |
| A, hostname `device-a.lan`, `aa:00:00:00:00:0a` | `device_tracker.pi_hole_aa_00_00_00_00_0a` | `device_tracker.device_a_lan` **[sim, regen]** |
| C, no hostname, `aa:00:00:00:00:0c`             | `device_tracker.pi_hole_aa_00_00_00_00_0c` | `device_tracker.aa_00_00_00_00_0c` **[inf]**   |

Accepted drawbacks: a `_2` suffix when another integration tracks the same shared device, or when two clients share a hostname (same as core); no MAC in the id of a device with a hostname; new trackers no longer start with the Pi-hole name, so an upgraded install mixes old `device_tracker.pi_hole_<mac>` and new `device_tracker.<hostname>` until the user regenerates.

Optional, not required: replace the tracker's `name` property by `_attr_name = None` for consistency with 4.3. Same result **[src]** (`entity.py:768-769`).

## 5. Fresh-install ids, English

Entry "Pi-hole", no area, `hass.config.language = "en"` (also any non-native language and any language the integration does not ship). Before = 1.25.x. After = this change **[calc]**, except where marked. "=" means unchanged.

| Platform       | Key                                   | Before                                               | After                                                            |
| -------------- | ------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------------------- |
| sensor         | `remaining_until_blocking_mode`       | `sensor.pi_hole_remaining_until_blocking_mode`       | =                                                                |
| sensor         | `ads_blocked_today`                   | `sensor.pi_hole_ads_blocked_today`                   | `sensor.pi_hole_ads_blocked_during_the_last_24_hours`            |
| sensor         | `ads_percentage_blocked_today`        | `sensor.pi_hole_ads_percentage_blocked_today`        | `sensor.pi_hole_ads_percentage_blocked_during_the_last_24_hours` |
| sensor         | `seen_clients`                        | `sensor.pi_hole_seen_clients`                        | =                                                                |
| sensor         | `dns_queries_today`                   | `sensor.pi_hole_dns_queries_today`                   | `sensor.pi_hole_dns_queries_during_the_last_24_hours`            |
| sensor         | `domains_blocked`                     | `sensor.pi_hole_domains_blocked`                     | =                                                                |
| sensor         | `dns_queries_cached`                  | `sensor.pi_hole_dns_queries_cached`                  | =                                                                |
| sensor         | `dns_queries_forwarded`               | `sensor.pi_hole_dns_queries_forwarded`               | =                                                                |
| sensor         | `dns_queries_frequency`               | `sensor.pi_hole_dns_queries_frequency`               | `sensor.pi_hole_average_number_of_dns_queries`                   |
| sensor         | `dns_unique_clients`                  | `sensor.pi_hole_dns_unique_clients`                  | =                                                                |
| sensor         | `dns_unique_domains`                  | `sensor.pi_hole_dns_unique_domains`                  | =                                                                |
| sensor         | `configured_clients`                  | `sensor.pi_hole_configured_clients`                  | =                                                                |
| sensor         | `dhcp_leases`                         | `sensor.pi_hole_dhcp_leases`                         | `sensor.pi_hole_active_dhcp_leases`                              |
| sensor         | `latest_data_refresh`                 | `sensor.pi_hole_latest_data_refresh`                 | =                                                                |
| sensor         | `memory_use`                          | `sensor.pi_hole_memory_use`                          | `sensor.pi_hole_memory_usage`                                    |
| sensor         | `cpu_use`                             | `sensor.pi_hole_cpu_use`                             | `sensor.pi_hole_cpu_usage` **[sim]**                             |
| sensor         | `cpu_temperature`                     | `sensor.pi_hole_cpu_temperature`                     | =                                                                |
| sensor         | `privacy_level`                       | `sensor.pi_hole_privacy_level`                       | =                                                                |
| sensor         | `ftl_info_message_count`              | `sensor.pi_hole_ftl_info_message_count`              | `sensor.pi_hole_ftl_diagnosis_messages_count`                    |
| sensor         | `auth_sessions`                       | `sensor.pi_hole_auth_sessions`                       | `sensor.pi_hole_active_sessions`                                 |
| sensor         | `account_access`                      | `sensor.pi_hole_account_access`                      | =                                                                |
| button         | `action_flush_arp`                    | `button.pi_hole_action_flush_arp`                    | `button.pi_hole_flush_the_network_table`                         |
| button         | `action_flush_logs`                   | `button.pi_hole_action_flush_logs`                   | `button.pi_hole_flush_the_dns_logs`                              |
| button         | `action_gravity`                      | `button.pi_hole_action_gravity`                      | `button.pi_hole_run_gravity`                                     |
| button         | `action_restartdns`                   | `button.pi_hole_action_restartdns`                   | `button.pi_hole_restart_pihole_ftl`                              |
| button         | `action_refresh_data`                 | `button.pi_hole_action_refresh_data`                 | `button.pi_hole_refresh_data`                                    |
| button         | `action_ftl_purge_diagnosis_messages` | `button.pi_hole_action_ftl_purge_diagnosis_messages` | `button.pi_hole_purge_ftl_diagnosis_messages`                    |
| binary_sensor  | `status`                              | `binary_sensor.pi_hole_status`                       | =                                                                |
| update         | `core_update_available`               | `update.pi_hole_core_update_available`               | `update.pi_hole_core_update`                                     |
| update         | `web_update_available`                | `update.pi_hole_web_update_available`                | `update.pi_hole_web_interface_update`                            |
| update         | `ftl_update_available`                | `update.pi_hole_ftl_update_available`                | `update.pi_hole_ftl_update`                                      |
| update         | `docker_update_available`             | `update.pi_hole_docker_update_available`             | `update.pi_hole_docker_update`                                   |
| switch (main)  | —                                     | `switch.pi_hole`                                     | =                                                                |
| switch (group) | `group`, group "Kids"                 | `switch.pi_hole_group_kids`                          | =                                                                |
| device_tracker | MAC                                   | `device_tracker.pi_hole_<mac>`                       | `device_tracker.<client device name>` (4.4)                      |

Totals: 19 server-device ids change (9 sensors, 6 buttons, 4 updates), 15 do not (12 sensors, the binary sensor, the 2 switches), and every new tracker changes.

After "Recreate entity IDs" with the device renamed "Pi-hole (Pi4)" in area "Serverraum": `sensor.serverraum_pi_hole_pi4_cpu_usage` **[sim]**, `switch.serverraum_pi_hole_pi4` (main), `switch.serverraum_pi_hole_pi4_group_kids`, and so on **[inf]**.

## 6. Other languages

Which languages give translated ids **[src]**: the integration ships `ar, cs, de, el, en, es, eu, fr, nb, nl, pl, pt-BR, ru, sk, sv, tr, uk`. Of these, `cs, de, es, eu, fr, nb, nl, pl, pt-BR, sk, sv, tr` are in `NATIVE_ENTITY_IDS` and give ids in that language; `ar, el, ru, uk` are not, and give English ids. The Norwegian file was named `no.json`, which Home Assistant never loads (its code is `nb`, used by core since 2023.6); it is renamed `nb.json` in this branch. A key missing from a language file falls back to English.

Example, French (`fr.json` translates every key), entry "Pi-hole" **[calc]**:

| Key                             | Fresh id in French                                                  |
| ------------------------------- | ------------------------------------------------------------------- |
| `cpu_use`                       | `sensor.pi_hole_utilisation_du_processeur`                          |
| `ads_blocked_today`             | `sensor.pi_hole_publicites_bloquees_durant_les_24_dernieres_heures` |
| `cpu_temperature`               | `sensor.pi_hole_temperature_cpu`                                    |
| `latest_data_refresh`           | `sensor.pi_hole_derniere_actualisation_des_donnees`                 |
| `remaining_until_blocking_mode` | `sensor.pi_hole_temps_restant_avant_le_mode_de_blocage`             |
| `action_gravity`                | `button.pi_hole_executer_gravity`                                   |
| `action_refresh_data`           | `button.pi_hole_rafraichir_les_donnees`                             |
| `status`                        | `binary_sensor.pi_hole_statut`                                      |
| `core_update_available`         | `update.pi_hole_mise_a_jour_core`                                   |
| group "Kids"                    | `switch.pi_hole_groupe_kids`                                        |
| main switch                     | `switch.pi_hole`                                                    |
| tracker, device A               | `device_tracker.device_a_lan`                                       |

Every shipped file now names every entity: `cpu_temperature`, `privacy_level` and `account_access`, missing from 12 of them, are added in this branch. Six more names left in English or in French (`configured_clients`, `cpu_use`, `memory_use`, `dns_queries_frequency`, `ftl_info_message_count`, `action_ftl_purge_diagnosis_messages`) are translated in `cs, de, nb, nl, pl, pt-BR, ru, sk, sv, tr, uk`. In German and Dutch the four updates keep their English names. A German install therefore gives e.g. `sensor.pi_hole_werbung_heute_blockiert`, `button.pi_hole_gravity_ausfuhren`, `switch.pi_hole_gruppe_kids` next to `update.pi_hole_core_update` **[calc]**. Completing a translation later changes the ids of entities created **after** that release, and the result of a regeneration; it never renames existing ids.

## 7. Upgrade behaviour

- First load after the upgrade: `async_get_or_create` finds the entry by unique id and calls `_async_update_entity` with the new `object_id_base` (the translated name, or `None`) and `suggested_object_id=None`. The entity id is **not** touched (`entity_registry.py:1648-1667`; `entity.entity_id = entry.entity_id`, `entity_platform.py:1176`) **[src]**. Same ids, history and statistics **[sim]**, disabled entities included (the registry update happens before the disabled check, `entity_platform.py:1143` vs `1206`) **[src]**.
- The main switch's registry entry also gets `has_entity_name=True` and `original_name=None` **[src]**; its id stays, its friendly name is the device name (4.3).
- Nothing else changes until the user clicks "Recreate entity IDs". The ids then become `[<area>_]<device name>_<translated name>` for the server-device entities, in the user's language when it is native (6), `[<area>_]<device name>` for the main switch, and `[<client area>_]<client device name>` for trackers. Home Assistant's rename carries history and long-term statistics over (core behaviour). Automations, scripts and dashboards that use the old ids are **not** updated by Home Assistant **[inf, to be confirmed against the frontend dialog]**: the notice must say so.
- New entities created on an existing install (a new Pi-hole group, a tracker for a new device, an entity added by a future release) get Home Assistant's id at once: translated name, area prefix if the device is in an area, e.g. `switch.serverraum_pi_hole_pi4_group_kids` next to an older `switch.pi_hole_group_default` **[src]** (creation uses the same parts as regeneration, `entity_registry.py:1729-1741`).
- A user-defined `entity_id_parts` setting is now respected (it was bypassed before) **[src]**.
- No registry or config-entry migration: Home Assistant rewrites `object_id_base` and `suggested_object_id` at every load.
- Downgrade to 1.25.x or earlier: the old code forces an id again, but the registry id wins (`entity_platform.py:1176`), so ids stay as they are **[src]**. The main switch's registry entry is rewritten back to `has_entity_name=False` at that load.
- A deleted entity that is re-added gets its old id back when it is free (`entity_registry.py:1696-1698`) **[src]**.

### Release-notes wording (draft)

> **Breaking change for new installations and new entities: entity ids now follow Home Assistant's naming.**
> The integration no longer chooses entity ids itself. Like core integrations, Home Assistant now builds them from the device name and the entity's translated name, and adds the area when you use **Recreate entity IDs** (#261).
>
> - **Existing installations:** nothing changes. Your entity ids, history, statistics and automations stay as they are.
> - **Recreate entity IDs** (device page or entity settings) now works for every Pi-hole entity. It renames the ids to `<area>_<device>_<entity name>`, in your Home Assistant language when Home Assistant supports native entity ids for it. History and statistics follow; update the automations, scripts and dashboards that use the old ids.
> - **New installations and new entities** (a new Pi-hole group, a newly tracked network device, a second Pi-hole) get the new ids at once. In English, 19 ids differ from earlier versions, e.g. `sensor.pi_hole_cpu_use` → `sensor.pi_hole_cpu_usage`, `button.pi_hole_action_gravity` → `button.pi_hole_run_gravity`, `update.pi_hole_core_update_available` → `update.pi_hole_core_update`. See the table in the documentation.
> - **Network device trackers** are now named after the device: `device_tracker.<hostname>` (or `device_tracker.<mac>` without hostname) instead of `device_tracker.<pi-hole name>_<mac>`.
> - The global switch now takes its name from the Pi-hole device; if you renamed the device, its displayed name follows.

## 8. Unique ids and lookups

- Unique ids do not change. The group switch unique id embeds the entry name (`{entry_id}/{name}_group_{group}`) and the countdown keys use it too; harmless because reconfigure keeps `CONF_NAME` (`config_flow.py:319`). Leave it: changing it would orphan every group entity **[src]**.
- `common.find_entity_*` look entities up by description key through `hass.data`, and `common.py` reads states through `entity.entity_id` set by the platform, never through a hard-coded id string, so any id works **[src]**.

## 9. Documentation

### Files and sections citing entity ids **[src]**

| File                                          | Lines / section                                                                                                                                                                                 | Change                                                                                                                                                                                                                          |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `README.md`                                   | top, before "## Description"                                                                                                                                                                    | add the notice below                                                                                                                                                                                                            |
| `README.md`                                   | 40 (link to the entity list), 160-199 (feature table)                                                                                                                                           | no id cited; no change                                                                                                                                                                                                          |
| `docs/guide-explained-entities.md`            | 5 (intro "name is depending on the name of the service")                                                                                                                                        | replace by: ids are `<domain>.<device name>_<entity name>`, the entity name being translated into the Home Assistant language; English shown; link to the README notice                                                         |
| `docs/guide-explained-entities.md`            | every `**Name:**` line: 16, 22, 28, 34, 69, 97, 103, 109, 115, 121, 127, 133, 154, 162, 168, 202, 206, 210, 214, 219, 223, 236, 255, 291, 295, 299, 303, 318, 345, 371, 384, 400, 418, 427, 454 | relabel "**Entity id (English):**" (these are ids, not names) and use the "After" column of 5, with `<device_name>` instead of `<service_name>`; 318 becomes `device_tracker.<network device name>` with a note on old trackers |
| `docs/guide-explained-entities.md`            | 483-501 (automation examples)                                                                                                                                                                   | ids unchanged in English (`switch.pi_hole`, group ids); add "adapt to your ids"                                                                                                                                                 |
| `docs/guide-configuring-refresh.md`           | 40-68 (table of ids per coordinator)                                                                                                                                                            | the 13 changed sensor and update ids of 5 (`button.<service_name>_*` stays generic); 126-127: `binary_sensor.pi_hole_status` unchanged                                                                                          |
| `docs/guide-database-optimization.md`         | 7-8, 26-27                                                                                                                                                                                      | ids unchanged in English; add that they are translated in other languages and to copy the real id from the entity settings                                                                                                      |
| `docs/guide-group-blocking.md`                | 12, 17, 102-135                                                                                                                                                                                 | ids unchanged in English; one line on translated group ids (`switch.pi_hole_groupe_…` in French)                                                                                                                                |
| `docs/guide-network-device-tracking.md`       | new short section "Entity ids"                                                                                                                                                                  | tracker ids follow the network device name; the Pi-hole's area is not inherited; old trackers keep `device_tracker.<service_name>_<mac>` until recreated                                                                        |
| `docs/guide-additional-config-information.md` | 37, 49                                                                                                                                                                                          | unchanged (Reconfigure still keeps ids)                                                                                                                                                                                         |
| `img/*.png`                                   | screenshots                                                                                                                                                                                     | not checked: may show old ids **[inf]**                                                                                                                                                                                         |

### README notice (draft)

> [!IMPORTANT]
> **Entity ids follow Home Assistant's naming since v1.26.0.**
> The integration no longer forces its own entity ids. As in core integrations, Home Assistant builds them from the area (when "Recreate entity IDs" is used), the device name and the entity's name, translated into your Home Assistant language when Home Assistant supports native entity ids for it.
>
> - **Already installed?** Nothing changes: your ids, history and automations are kept.
> - **Want ids that include the area and your device name?** Open the Pi-hole device (or select entities in Settings > Devices & services > Entities) and use **Recreate entity IDs**. History and statistics are kept; update the automations, scripts and dashboards that use the old ids.
> - **New installation, new group or new network device?** Ids follow the new naming at once, for example `sensor.pi_hole_cpu_usage` (was `sensor.pi_hole_cpu_use`) and `device_tracker.my_phone` (was `device_tracker.pi_hole_aa_bb_cc_dd_ee_ff`). The [entity list](docs/guide-explained-entities.md) gives the English ids.

## 10. Test plan (single `integration` scope)

New file `tests/test_entity_ids.py`: all six platforms, every description, a group `Kids`, network devices from `tests/fixtures/network_devices.json`, trackers enabled through `patch.object(PiHoleV6DeviceTracker, "_attr_entity_registry_enabled_default", new=True)`, disabled-by-default entities enabled through the registry (or asserted on registry entries, which exist for disabled entities too), and fake `async_get_live_data` / `async_get_stats_data` / `call_get_ftl_info_messages` / `call_logout` as in `tests/test_cpu_temperature.py` and the `Harness` of `tests/test_device_tracker.py`. Assert through the registry by unique id (`{entry_id}/{key}`, `{entry_id}/Switch`, `{entry_id}/{name}_group_kids`, the MAC for trackers). Unload entries at the end.

1. **Fresh install, English**: parametrized over the full table of 5 (every key of every platform, main switch, group "Kids", trackers A and C). Also: `suggested_object_id is None` everywhere; `object_id_base` equals the English name (`"CPU usage"`, `"Group Kids"`), `None` for the main switch and trackers; the main switch has `has_entity_name is True` and its state's `friendly_name == "Pi-hole"`.
2. **Fresh install, other languages**: `hass.config.language` set before the entry is set up, once per shipped language, so that the integration's own file is loaded. Native languages: every id is built from the name read in the language file, or in `en.json` when the file lacks it. Non-native languages: the English ids. No translated wording is written in the tests, so a translation can be reworded or completed without touching them.
3. **Upgrade keeps the id**: pre-register each entity as 1.25.0 left it (`suggested_object_id="pi_hole_cpu_use"`, main switch with `has_entity_name=False` and `original_name="Pi-hole"`, tracker `suggested_object_id="pi_hole_aa_00_00_00_00_0a"` under the MAC, plus one `_2` variant). After setup: same `entity_id`, a state exists, same `unique_id`, `object_id_base` updated, `suggested_object_id is None`; main switch `has_entity_name is True`.
4. **Regeneration**: area "Serverraum"; server device `name_by_user="Pi-hole (Pi4)"` and `area_id`. `async_regenerate_entity_id` gives `sensor.serverraum_pi_hole_pi4_cpu_usage`, `button.serverraum_pi_hole_pi4_run_gravity`, `binary_sensor.serverraum_pi_hole_pi4_status`, `update.serverraum_pi_hole_pi4_core_update`, `switch.serverraum_pi_hole_pi4_group_kids`, `switch.serverraum_pi_hole_pi4` (main). On an upgraded registry (test 3 state) it gives the same. Tracker: `device_tracker.device_a_lan` (Pi-hole area and name **not** used); with the client device in area "Buero", `device_tracker.buero_device_a_lan`. The entry is reloaded first: the platforms are set up concurrently, so on a first setup the client device may be created before the Pi-hole device and miss its link to it. Apply one regeneration with `async_update_entity(entity_id, new_entity_id=…)`: the state moves, the unique id is kept.
5. **Two entries named "Pi-hole"**: the second gets `_2` at creation (`sensor.pi_hole_cpu_usage_2`); after renaming the devices "Pi-hole (Pi4)" / "Pi-hole (Un)" in "Serverraum", regeneration with shared `reserved_entity_ids` gives distinct `serverraum_pi_hole_pi4_*` / `serverraum_pi_hole_un_*` ids.
6. **Tracker naming**: device C gives `device_tracker.aa_00_00_00_00_0c`; a second client with the same hostname, or another integration's tracker on the same MAC device, gets `_2`. After device C gets a hostname and the entry is reloaded, the id is unchanged until regeneration.
7. **New entity on a device that already has an area**: a group "Guests" added at a refresh after the server device got an area is created as `switch.serverraum_pi_hole_pi4_group_guests`.
8. **Group placeholder**: group "Kids Room" gives `switch.pi_hole_group_kids_room` (English) and `switch.pi_hole_groupe_kids_room` (French); the friendly name is "Pi-hole Group Kids Room".
9. **Unit**: on constructed entities of each class (MagicMock coordinator, as in `test_device_info_links_entity_to_its_mac_device`), `entity.entity_id is None` after `__init__`, and no class of the integration defines `suggested_object_id` (`"suggested_object_id" not in vars(cls)` for each). `PiHoleV6Switch` has `_attr_name is None` and does not override `name`.
10. **Translations**: every translation file's `entity.switch.group.name` contains `{group_name}` (guards the Greek bug of 11), and every file is named after a language code Home Assistant knows (guards the Norwegian one).

Existing tests: their hard-coded ids (`switch.pihole`, `switch.pihole_group_kids`, `sensor.pihole_remaining_until_blocking_mode`, and the pre-registered `sensor.pihole_cpu_temperature` / `sensor.pihole_privacy_level`) are all ids whose English name slug equals the key, or pre-registered, so they keep passing **[inf]**. Run the full suite.

## 11. Risks and open questions

Risks:

- **[inf]** Users who copy ids from the documentation or community posts get different ids on a fresh install (19 in English, all in a native non-English language). Mitigation: README notice, updated docs, release notes.
- **[inf]** Automations matching `device_tracker.pi_hole_*` miss trackers created after the upgrade. Mitigation: release notes.
- **[src]** Translations now shape fresh ids: rewording an entity name in `en.json` or another file changes the ids of entities created after that release. Mitigation: the review point added to `CLAUDE.md`.
- **[src] Greek group placeholder**: `el.json` has `"Ομάδα {όνομα_ομάδας}"`. `_substitute_name_placeholders` raises `KeyError` on it: on the stable channel Home Assistant logs a warning and shows the raw text for every group (all Greek group switches display the same name); on beta/dev channels it raises `HomeAssistantError` (`entity.py:739-760`). Ids are unaffected (Greek is not native, ids are English). Pre-existing; fix to `{group_name}` in this branch (test 10).
- **[src] Norwegian file name**: `no.json` did not match Home Assistant's `nb`, so Norwegian users got English names. Renamed to `nb.json` in this branch (maintainer decision): their names, and the ids of their new entities, are now Norwegian where translated.
- **[inf]** The frontend's "Recreate entity IDs" dialog may or may not offer to update references; the notice wording assumes it does not. Check in the 2026.11 frontend before release.

Open questions for the maintainer:

1. ~~Tracker base~~: decided, B. ~~Group switch base~~: moot, Home Assistant's default gives `group_<name>` in English.
2. **Release level.** Fresh ids change for 19 server-device entities in English and for all of them in native non-English languages; existing installs are untouched. Recommendation: a **minor** release (not a patch) with a "Breaking changes" section at the top of the notes, since no existing installation changes without the user's action. A major version is defensible if you consider documented ids part of the interface. The README notice names v1.26.0: adjust it if the release gets another number.
3. ~~Main switch~~: moved to `has_entity_name = True` / `_attr_name = None` in this branch (4.3). Its id is unchanged; its displayed name follows a renamed device.
4. ~~Norwegian~~: decided, `no.json` renamed to `nb.json` in this branch.
5. **README FAQ**: is the notice enough, or also a FAQ entry "How do I get the area in my entity ids?"
6. **Notice lifetime**: keep the README notice for how many releases?
