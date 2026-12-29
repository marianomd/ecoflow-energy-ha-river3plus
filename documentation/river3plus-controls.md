# RIVER 3 Plus controls, local version

This version extends EcoFlow Energy 1.33.0 for the **R631 RIVER 3 Plus** over
the existing EcoFlow account connection. Account discovery, existing sensor
identities and the AC-output binary sensor are preserved. No BLE connection
or manually entered serial is required.

The community project is a useful implementation reference, not a complete
official device API. Some of its published ranges differ from the product
manual. The controls below are implemented against its model-specific wire
schema. On the observed R631, **15 settings have device readings and 15
controls passed changed-value write/read-back tests**. The exact tested values
including the owner's AC test, are recorded below. DC idle shutdown was removed from this local version at the owner’s request.

| Control | Available values | Write field / reported state |
|---|---|---|
| AC output | On/off | 76 / AC output flow |
| 12 V output | On/off | 18 / 12 V output flow |
| X-Boost | On/off | 25 / X-Boost enabled |
| Beeper | On/off | 9 / beeper enabled |
| Output port memory | On/off | 141 / status field 147 |
| Backup reserve enabled | On/off, retaining the reserve level | 43, inner 1 / status field 7 |
| Backup reserve level | 0-100%, within the reported charge/discharge limits | 43, inner 2 / status field 8 |
| Charge limit | 50-100% | 33 / status field 270 |
| Discharge limit | 0-30% | 34 / status field 271 |
| AC charging power | 50-380 W, whole watts | 54 / status field 209 |
| Car input current | 4, 6 or 8 A | 87 / status field 356 |
| DC charging mode | Auto, car or solar | 90 / status field 148 |
| Screen timeout | 10 s, 30 s, 1 min, 5 min, 30 min or Never | 12 / status field 18 |
| Device idle shutdown | Never, 30 min, 1, 2, 4, 6, 12 or 24 h | 13 / status field 17 |
| AC idle shutdown | Never, 30 min, 1, 2, 6, 12 or 24 h | 10 / status field 19 |

## Confirmation and model limits

All controls require account sign-in and an actual device reading. An
unreported setting stays unavailable. Writes are serialized; they complete
only once the device reports the requested value, within 20 seconds. The
entity continues to show the device's reading if a command is rejected or
not confirmed. An MQTT publish alone is not treated as success.

The RIVER backup reserve uses a different nested command from the Delta 3
reserve. Its enable flag and level are sent together, preserving whichever
member the user did not change. Missing counterparts are never defaulted.
Charge/discharge limit changes cannot leave an enabled reserve outside those
limits; turn the reserve off or adjust its level first.

The AC charging write sends only the RIVER power field. It does not add the
Delta 3 charging-mode companion. The limit is capped at the base station's
380 W rating. A larger extra-battery charging range requires separate
validation; no range is inferred from battery presence.

Zero screen timeout means **Never turn the display off**. It does not mean
black screen. Ten seconds at night still allows brief wake-ups when the
station's charging or output state changes.

## Deliberately not exposed

The schema contains additional fields whose presence does not establish a
working user control: permanent LCD off/brightness, LED modes, USB switching,
output frequency, clock/firmware management, calibration, and native task
creation. No raw arbitrary-command service is added. These need supported
values, observed device behavior and a confirmation path before being offered.

## Screen schedule

The included blueprint at
`blueprints/automation/ecoflow_river3plus_screen_schedule.yaml` keeps the
display on from **07:00 to 00:00** and selects **10 seconds from 00:00 to
07:00**. It reapplies the setting at Home Assistant startup and when the
selector recovers from unavailable/unknown. It must be imported and bound
to the screen-timeout entity before use. Packaging alone does not enable it.
The example uses 07:00 and midnight. Importing the repository alone does not
create an automation or bind a particular device entity.

## Validation of this build

Build `1.33.0+river3.4` is based on upstream tag `v1.33.0`, commit
`6a34a7e673ff5f1fd4539ef9e7cc0b4100a7145a`.

Before the distribution changes in revision 4, 737 selected tests passed on
2026-12-29 using the installed Home Assistant
2026.12.4 Python environment in a separate process. They cover RIVER routing,
the wire fields, value bounds, reserve preservation, device confirmation,
existing Delta/RIVER parsers and controls, manifest and entity translations.
Ruff and `git diff --check` passed.

An isolated Home Assistant instance also passed the 15 platform entity routes,
a coordinator write with simulated MQTT, blueprint schema validation and the
00:00 / 07:00 schedule boundaries. No production config or real device channel
was used in those software checks.

The live tests used the existing saved account and config entry. Every changed
setting was restored and compared with its initial device reading. The assisted tests kept AC on. The owner separately exercised AC manually,
confirmed by both the switch and binary sensor. Existing sensor identities
and energy counters were preserved.

| Control | Observed live test | Result |
|---|---|---|
| Screen timeout | 10 seconds → Never → 10 seconds | Confirmed |
| 12 V output | Off → On → Off | Confirmed |
| X-Boost | On → Off → On | Confirmed |
| Beeper | On → Off → On | Confirmed |
| Output port memory | On → Off → On | Confirmed |
| Backup reserve enabled | Off → On → Off | Confirmed |
| Charge limit | 90 → 91 → 90% | Confirmed |
| Discharge limit | 0 → 1 → 0% | Confirmed |
| AC charging power | 100 → 110 → 100 W | Confirmed |
| Car input current | 8 → 6 → 8 A | Confirmed |
| Backup reserve level | 50 → 51 → 50%, reserve remained off | Confirmed in revision 2 |
| Device idle shutdown | 24 → 12 → 24 hours | Confirmed |
| AC idle shutdown | 12 → 24 → 12 hours | Confirmed |
| DC charging mode | Auto → Car → Auto | Confirmed |
| AC output | On → Off → On, exercised by the owner | Confirmed by both AC entities |
| DC idle shutdown | No `dc_standby_time_min` reading received | Retired in revision 3; no entity offered |

Revision 2 accepts the exact integer 0/1 representation used by the shared
parser for the backup enable flag. It preserves false when changing the level,
and enforces enabled-reserve bounds for integer reports too. Other values in
the advertised ranges were not swept on hardware; every future write still
requires a matching device report.

## Installation and updates

The release asset `ecoflow_energy.zip` has `manifest.json`, the component files
and the MIT license at its root. Extract it into
`config/custom_components/ecoflow_energy` for a manual installation. The source
archive has the full repository layout instead. Back up the installed component
before replacing it and restarting Home Assistant. Existing account entries are
reused.

For managed updates, use `marianomd/ecoflow-energy-ha-river3plus` as the installed
Marketplace/HACS provider for the unchanged `ecoflow_energy` domain. Leaving the
original repository registered as its installed provider allows its updates to
replace the fork. See [fork installation and update ownership](../FORK.md).

## Sources

- [RIVER 3 Plus community controls](https://github.com/foxthefox/ioBroker.ecoflow-mqtt/blob/main/doc/devices/river3plus.md)
- [Model dictionary and set_dp3 schema](https://github.com/foxthefox/ioBroker.ecoflow-mqtt/blob/main/lib/dict_data/ef_river3plus_data.js)
- [EcoFlow RIVER 3 Plus manual](https://manuals.ecoflow.com/us/product/river-3-plus?lang=en_US)

The community dictionary lists a 305 W AC charging ceiling and a 30% reserve
ceiling. These are not presented as authoritative hardware limits: the manual
rates the base unit for 380 W AC input, and reserve values must remain within
the owner's actual charge/discharge limits. All values still require device
confirmation. This version's supported scope is the 15 controls above, not
every field appearing in a protobuf schema.
