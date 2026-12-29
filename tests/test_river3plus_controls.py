"""R631 wire contract, model bounds, preserved settings and real confirmation."""

from __future__ import annotations

import asyncio

import pytest
from ecoflow_energy.const import (
    DELTA3_SWITCHES,
    RIVER3PLUS_NUMBERS,
    RIVER3PLUS_SELECTS,
    RIVER3PLUS_SWITCHES,
    filter_defs_for_serial,
    readback_binary_defs_for_serial,
)
from ecoflow_energy.ecoflow.parsers.delta3_proto import parse_delta3_display_property
from ecoflow_energy.ecoflow.proto.decoder import decode_header_message
from ecoflow_energy.ecoflow.proto.ecocharge_pb2 import Delta3DisplayProperty
from ecoflow_energy.ecoflow.proto_encoding import encode_field_varint
from ecoflow_energy.ecoflow.river3plus_controls import (
    CONTROLS,
    build_write,
    is_river3plus,
    send_confirmed,
    state_known,
)

SERIAL = "R631TEST00000001"
STATE = {
    "max_charge_soc_pct": 90,
    "min_discharge_soc_pct": 10,
    "backup_reserve_enabled": True,
    "river_backup_reserve_soc_pct": 30,
}

# Independent transcription of the published RIVER 3 Plus set_dp3 schema.
SCALAR_WRITES = [
    ("ac_out_switch", False, 76, 0),
    ("dc_12v_out_switch", True, 18, 1),
    ("xboost_switch", False, 25, 0),
    ("beeper_switch", True, 9, 1),
    ("output_port_memory", True, 141, 1),
    ("max_charge_soc", 80, 33, 80),
    ("min_discharge_soc", 15, 34, 15),
    ("ac_charge_power_limit", 100, 54, 100),
    ("dc_input_current", 6, 87, 6),
    ("screen_timeout", 0, 12, 0),
    ("device_idle_shutdown", 0, 13, 0),
    ("ac1_idle_shutdown", 120, 10, 120),
    ("dc_charging_mode", 2, 90, 2),
]


@pytest.mark.parametrize(("key", "value", "field", "wire"), SCALAR_WRITES)
def test_only_the_documented_setting_is_in_the_frame(key, value, field, wire):
    payload, _ = build_write(SERIAL, key, value, STATE, seq=123)
    headers, _ = decode_header_message(payload)
    assert len(headers) == 1
    assert bytes.fromhex(headers[0]["pdata"]) == encode_field_varint(field, wire)
    assert headers[0]["cmd_func"] == 254
    assert headers[0]["cmd_id"] == 17


def test_river_charge_power_does_not_send_delta_mode_companion():
    payload, _ = build_write(SERIAL, "ac_charge_power_limit", 50, STATE)
    headers, _ = decode_header_message(payload)
    assert bytes.fromhex(headers[0]["pdata"]) == encode_field_varint(54, 50)


def test_reserve_level_preserves_enable_and_uses_river_nested_field():
    from ecoflow_energy.ecoflow.proto_encoding import encode_field_bytes

    payload, expected = build_write(SERIAL, "backup_reserve_soc", 80, STATE)
    headers, _ = decode_header_message(payload)
    assert bytes.fromhex(headers[0]["pdata"]) == encode_field_bytes(
        43, encode_field_varint(1, 1) + encode_field_varint(2, 80)
    )
    assert expected == {
        "backup_reserve_enabled": True,
        "river_backup_reserve_soc_pct": 80,
    }


def test_reserve_switch_preserves_level_instead_of_resetting_it():
    _, expected = build_write(SERIAL, "energy_backup_switch", False, STATE)
    assert expected == {
        "backup_reserve_enabled": False,
        "river_backup_reserve_soc_pct": 30,
    }


@pytest.mark.parametrize("enabled", [0, 1])
def test_reserve_level_preserves_the_integer_switch_reported_by_r631(enabled):
    _, expected = build_write(
        SERIAL, "backup_reserve_soc", 31, STATE | {"backup_reserve_enabled": enabled}
    )
    assert expected == {
        "backup_reserve_enabled": bool(enabled),
        "river_backup_reserve_soc_pct": 31,
    }


@pytest.mark.parametrize(
    "missing", ["backup_reserve_enabled", "river_backup_reserve_soc_pct"]
)
def test_a_missing_backup_counterpart_is_not_replaced_with_a_default(missing):
    data = dict(STATE)
    del data[missing]
    key, value = (
        ("backup_reserve_soc", 20)
        if missing.endswith("enabled")
        else ("energy_backup_switch", False)
    )
    with pytest.raises(ValueError, match="reported"):
        build_write(SERIAL, key, value, data)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_charge_soc", 49),
        ("max_charge_soc", 101),
        ("min_discharge_soc", 31),
        ("min_discharge_soc", -1),
        ("ac_charge_power_limit", 2400),
        ("ac_charge_power_limit", 49),
        ("dc_input_current", 5),
        ("dc_input_current", 10),
        ("screen_timeout", 1),
        ("screen_timeout", 47),
        ("dc_charging_mode", 3),
        ("max_charge_soc", float("nan")),
        ("max_charge_soc", float("inf")),
        ("max_charge_soc", True),
        ("max_charge_soc", 80.5),
        ("ac_out_switch", 0),
        ("backup_reserve_soc", 95),
    ],
)
def test_unsupported_values_are_rejected_before_a_frame_is_built(key, value):
    with pytest.raises(ValueError):
        build_write(SERIAL, key, value, STATE)


@pytest.mark.parametrize(
    ("key", "value", "state"),
    [
        ("max_charge_soc", 50, STATE | {"river_backup_reserve_soc_pct": 80}),
        (
            "max_charge_soc",
            50,
            STATE | {"backup_reserve_enabled": 1, "river_backup_reserve_soc_pct": 80},
        ),
        ("min_discharge_soc", 30, STATE | {"river_backup_reserve_soc_pct": 20}),
        ("energy_backup_switch", True, STATE | {"river_backup_reserve_soc_pct": 95}),
        ("max_charge_soc", 80, STATE | {"river_backup_reserve_soc_pct": None}),
    ],
)
def test_enabled_reserve_cannot_be_stranded_outside_the_battery_limits(
    key, value, state
):
    with pytest.raises(ValueError, match="reserve"):
        build_write(SERIAL, key, value, state)


def test_disabling_reserve_can_recover_an_inconsistent_device_setting():
    _, expected = build_write(
        SERIAL,
        "energy_backup_switch",
        False,
        STATE | {"river_backup_reserve_soc_pct": 95},
    )
    assert expected == {
        "backup_reserve_enabled": False,
        "river_backup_reserve_soc_pct": 95,
    }


@pytest.mark.parametrize("prefix", ["R655", "R653", "R635", "R632", "D3M1", ""])
def test_neighbouring_models_do_not_get_this_write_route(prefix):
    assert not is_river3plus(prefix + "TEST00000001")
    with pytest.raises(ValueError):
        build_write(prefix + "TEST00000001", "screen_timeout", 10, STATE)


def test_extra_status_fields_preserve_zero_and_false():
    encoded = b"".join(
        encode_field_varint(field, value)
        for field, value in [(8, 0), (147, 0), (148, 0), (356, 4)]
    )
    message = Delta3DisplayProperty.FromString(encoded)
    parsed = parse_delta3_display_property(
        {
            "energy_backup_start_soc": message.energy_backup_start_soc,
            "output_power_off_memory": message.output_power_off_memory,
            "pv_chg_type": message.pv_chg_type,
            "plug_in_info_pv_dc_amp_max": message.plug_in_info_pv_dc_amp_max,
        }
    )
    assert parsed["river_backup_reserve_soc_pct"] == 0
    assert parsed["output_port_memory_enabled"] is False
    assert parsed["dc_charging_mode"] == 0
    assert parsed["dc_input_current_a"] == 4


def test_all_fifteen_entities_have_a_command_and_a_readback():
    definitions = RIVER3PLUS_SWITCHES + RIVER3PLUS_NUMBERS + RIVER3PLUS_SELECTS
    assert len(definitions) == len(CONTROLS) == 15
    assert {d.key for d in definitions} == set(CONTROLS)
    assert all(d.state_key == CONTROLS[d.key].state_key for d in definitions)
    assert all(d.enhanced_only for d in definitions)
    assert len(filter_defs_for_serial(RIVER3PLUS_SWITCHES, SERIAL)) == 6
    assert len(filter_defs_for_serial(RIVER3PLUS_NUMBERS, SERIAL)) == 5
    assert len(filter_defs_for_serial(RIVER3PLUS_SELECTS, SERIAL)) == 4


def test_the_existing_ac_binary_sensor_is_preserved():
    assert [
        d.key for d in readback_binary_defs_for_serial(DELTA3_SWITCHES, SERIAL)
    ] == ["ac_out_flow"]


def test_unreported_state_is_not_fabricated_but_false_is_known():
    assert not state_known("ac_out_switch", {})
    assert state_known("ac_out_switch", {"ac_out_flow": False})
    assert state_known("screen_timeout", {"screen_off_time_sec": 0})
    assert not state_known("screen_timeout", {"screen_off_time_sec": float("nan")})
    assert not state_known("screen_timeout", {"screen_off_time_sec": 999})


class Reports:
    def __init__(self):
        self.data = {"timeout": 0}
        self.listener = None
        self.sent = []
        self.removed = False

    def subscribe(self, listener):
        self.listener = listener
        return self.unsubscribe

    def unsubscribe(self):
        self.listener = None
        self.removed = True

    async def send(self, payload):
        self.sent.append(payload)
        return True

    def report(self, value):
        self.data["timeout"] = value
        if self.listener:
            self.listener()


@pytest.mark.asyncio
async def test_a_broker_publish_does_not_count_as_device_confirmation():
    reports = Reports()
    with pytest.raises(TimeoutError):
        await send_confirmed(
            b"setting",
            {"timeout": 10},
            read_data=lambda: reports.data,
            subscribe=reports.subscribe,
            send=reports.send,
            timeout=0.01,
        )
    assert reports.data["timeout"] == 0
    assert reports.removed


@pytest.mark.asyncio
async def test_an_actual_matching_report_confirms_the_write():
    reports = Reports()
    task = asyncio.create_task(
        send_confirmed(
            b"setting",
            {"timeout": 10},
            read_data=lambda: reports.data,
            subscribe=reports.subscribe,
            send=reports.send,
            timeout=1,
        )
    )
    await asyncio.sleep(0)
    reports.report(30)
    assert not task.done()
    reports.report(10)
    await task
    assert reports.sent == [b"setting"]
    assert reports.removed


@pytest.mark.asyncio
async def test_an_already_applied_setting_needs_no_write():
    reports = Reports()
    await send_confirmed(
        b"setting",
        {"timeout": 0},
        read_data=lambda: reports.data,
        subscribe=reports.subscribe,
        send=reports.send,
    )
    assert reports.sent == []
