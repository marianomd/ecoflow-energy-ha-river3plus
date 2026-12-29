# RIVER 3 Plus - Entity Reference

Controls for the R631 RIVER 3 Plus in Enhanced Mode. Each setting requires a
device reading and every write waits for the reported value. Existing telemetry
and the AC Output binary sensor retain their identities. Other RIVER models do
not inherit these writes.

**Totals:** 6 switches, 5 numbers, 4 selects, in addition to the existing sensors.

See the [wire fields, limits and hardware validation](../river3plus-controls.md)
for the exact tested values. The DC idle timer is not exposed.

## Switches

| Entity | Description |
|:---|:---|
| AC Output | Enable or disable the AC output |
| 12V Output | Enable or disable the 12 V output |
| X-Boost | Enable or disable X-Boost |
| Beeper | Enable or disable the audible feedback |
| Output Port Memory | Retain the output-port state |
| Backup Reserve | Enable or disable the reserve, retaining its level |

## Numbers

| Entity | Unit | Description |
|:---|:---:|:---|
| Charge Limit | % | Upper battery charge limit |
| Discharge Limit | % | Lower battery discharge limit |
| Backup Reserve Level | % | Reserve level within the reported battery limits |
| AC Charge Power | W | AC charging power limit for the base station |
| Car Input Current | A | Car input current limit |

## Selects

| Entity | Description |
|:---|:---|
| Screen Timeout | Screen timeout, including Never |
| Device Idle Shutdown | Device shutdown time when idle |
| AC Idle Shutdown | AC output shutdown time when idle |
| DC Charging Mode | Auto, car or solar charging mode |
