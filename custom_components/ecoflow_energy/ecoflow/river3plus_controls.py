"""R631 controls from the published RIVER 3 Plus set_dp3 schema.

The community schema is documented at
https://github.com/foxthefox/ioBroker.ecoflow-mqtt/blob/main/lib/dict_data/ef_river3plus_data.js
These are model-specific writes: Delta 3 charging and reserve commands must
not be reused for a RIVER 3 Plus. Only the fields listed here may be written.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .energy_stream import build_delta3_config_write_payload
from .proto_encoding import encode_field_varint

SCREEN_VALUES = {
    10: "10_seconds",
    30: "30_seconds",
    60: "1_minute",
    300: "5_minutes",
    1800: "30_minutes",
    0: "never",
}
IDLE_VALUES = {
    0: "never",
    30: "30_minutes",
    60: "1_hour",
    120: "2_hours",
    360: "6_hours",
    720: "12_hours",
    1440: "24_hours",
}
DEVICE_IDLE_VALUES = dict(sorted((IDLE_VALUES | {240: "4_hours"}).items()))
DC_MODE_VALUES = {0: "auto", 1: "car", 2: "solar"}


@dataclass(frozen=True)
class Control:
    """One documented setting and its separate write/read-back identities."""

    platform: str
    field: int
    state_key: str
    minimum: int = 0
    maximum: int = 1
    step: int = 1
    choices: tuple[int, ...] = ()
    nested_field: int | None = None


CONTROLS: dict[str, Control] = {
    "ac_out_switch": Control("switch", 76, "ac_out_flow"),
    "dc_12v_out_switch": Control("switch", 18, "dc_12v_out_flow"),
    "xboost_switch": Control("switch", 25, "xboost_enabled"),
    "beeper_switch": Control("switch", 9, "beeper_enabled"),
    "output_port_memory": Control("switch", 141, "output_port_memory_enabled"),
    "energy_backup_switch": Control(
        "switch", 43, "backup_reserve_enabled", nested_field=1
    ),
    "max_charge_soc": Control("number", 33, "max_charge_soc_pct", 50, 100),
    "min_discharge_soc": Control("number", 34, "min_discharge_soc_pct", 0, 30),
    # A base RIVER 3 Plus is rated for 380 W AC input. Extra-battery ceilings
    # are deliberately not inferred from another model or a pack count.
    "ac_charge_power_limit": Control("number", 54, "ac_charge_power_limit_w", 50, 380),
    "backup_reserve_soc": Control(
        "number", 43, "river_backup_reserve_soc_pct", 0, 100, nested_field=2
    ),
    "dc_input_current": Control("number", 87, "dc_input_current_a", 4, 8, 2),
    "screen_timeout": Control(
        "select", 12, "screen_off_time_sec", choices=tuple(SCREEN_VALUES)
    ),
    "device_idle_shutdown": Control(
        "select", 13, "dev_standby_time_min", choices=tuple(DEVICE_IDLE_VALUES)
    ),
    "ac1_idle_shutdown": Control(
        "select", 10, "ac_standby_time_min", choices=tuple(IDLE_VALUES)
    ),
    "dc_charging_mode": Control(
        "select", 90, "dc_charging_mode", choices=tuple(DC_MODE_VALUES)
    ),
}


def is_river3plus(device_sn: str) -> bool:
    """Target R631 only; similar product names never grant a write route."""
    return bool(device_sn) and device_sn[:4].upper() == "R631"


def state_known(key: str, data: Mapping[str, Any]) -> bool:
    """Require a device reading, including a real zero or false."""
    control = CONTROLS.get(key)
    if control is None:
        return False
    value = data.get(control.state_key)
    if control.platform == "switch":
        return isinstance(value, (bool, int)) and value in (False, True, 0, 1)
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and (not control.choices or value in control.choices)
    )


def _integer(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("a whole numeric value is required")
    if not math.isfinite(value) or int(value) != value:
        raise ValueError("a finite whole numeric value is required")
    return int(value)


def build_write(
    device_sn: str, key: str, value: Any, data: Mapping[str, Any], *, seq: int = 0
) -> tuple[bytes, dict[str, Any]]:
    """Build a bounded write and the device values needed to confirm it.

    Backup enable and level share a submessage; preserve the other member.
    No defaults are invented for an unreported counterpart.
    """
    if not is_river3plus(device_sn) or key not in CONTROLS:
        raise ValueError("control is not supported on this device")
    control = CONTROLS[key]
    if control.platform == "switch":
        if not isinstance(value, bool):
            raise ValueError("a boolean value is required")
        wire = int(value)
    else:
        wire = _integer(value)
        if control.choices:
            if wire not in control.choices:
                raise ValueError("value is not one of the documented options")
        elif not (
            control.minimum <= wire <= control.maximum
            and (wire - control.minimum) % control.step == 0
        ):
            raise ValueError(
                f"value must be {control.minimum}..{control.maximum}, "
                f"step {control.step}"
            )

    def battery_bounds() -> tuple[int, int]:
        max_soc = data.get("max_charge_soc_pct")
        min_soc = data.get("min_discharge_soc_pct")
        if max_soc is None or min_soc is None:
            raise ValueError("charge and discharge limits have not been reported yet")
        low = wire if key == "min_discharge_soc" else _integer(min_soc)
        high = wire if key == "max_charge_soc" else _integer(max_soc)
        if not 0 <= low < high <= 100:
            raise ValueError("discharge limit must remain below charge limit")
        return low, high

    expected = {control.state_key: value if control.platform == "switch" else wire}
    if key in {"max_charge_soc", "min_discharge_soc", "backup_reserve_soc"}:
        low, high = battery_bounds()
        if key == "backup_reserve_soc" and not low <= wire <= high:
            raise ValueError(
                "backup reserve must be between discharge and charge limits"
            )
        if (
            key != "backup_reserve_soc"
            and state_known("energy_backup_switch", data)
            and bool(data["backup_reserve_enabled"])
        ):
            reserve = data.get("river_backup_reserve_soc_pct")
            if reserve is None:
                raise ValueError("the enabled backup reserve has not been reported yet")
            if not low <= _integer(reserve) <= high:
                raise ValueError(
                    "the enabled backup reserve must remain within the limits"
                )

    submessage = None
    if control.nested_field is not None:
        enabled = (
            value
            if key == "energy_backup_switch"
            else data.get("backup_reserve_enabled")
        )
        level = (
            wire
            if key == "backup_reserve_soc"
            else data.get("river_backup_reserve_soc_pct")
        )
        if (
            not isinstance(enabled, (bool, int))
            or enabled not in (False, True, 0, 1)
            or level is None
        ):
            raise ValueError("backup enable and level must both be reported first")
        # The shared parser reports this switch as integer 0/1 on R631;
        # accept that exact representation, preserving explicit false.
        enabled = bool(enabled)
        level = _integer(level)
        if not 0 <= level <= 100:
            raise ValueError("reported backup reserve is out of range")
        if enabled:
            low, high = battery_bounds()
            if not low <= level <= high:
                raise ValueError(
                    "the enabled backup reserve must remain within the limits"
                )
        submessage = encode_field_varint(1, int(enabled)) + encode_field_varint(
            2, level
        )
        expected = {
            "backup_reserve_enabled": enabled,
            "river_backup_reserve_soc_pct": level,
        }

    payload = build_delta3_config_write_payload(
        control.field, wire, device_sn, seq=seq, submessage=submessage
    )
    return payload, expected


async def send_confirmed(
    payload: bytes,
    expected: Mapping[str, Any],
    *,
    read_data: Callable[[], Mapping[str, Any]],
    subscribe: Callable[[Callable[[], None]], Callable[[], None]],
    send: Callable[[bytes], Awaitable[bool]],
    timeout: float = 20,
) -> None:
    """Wait for the actual report; a broker publish is not device confirmation."""
    if all(read_data().get(key) == value for key, value in expected.items()):
        return
    confirmed = asyncio.Event()

    def changed() -> None:
        if all(read_data().get(key) == value for key, value in expected.items()):
            confirmed.set()

    unsubscribe = subscribe(changed)
    try:
        if not await send(payload):
            raise ConnectionError("the device command could not be sent")
        await asyncio.wait_for(confirmed.wait(), timeout)
    finally:
        unsubscribe()
