"""Unit tests for custom dishwasher features in Home Connect Local (homeconnect_ws)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import importlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock

_STUBBED = False
if "homeconnect_websocket" not in sys.modules:
    _STUBBED = True
    hc_ws = types.ModuleType("homeconnect_websocket")
    hc_ws_ent = types.ModuleType("homeconnect_websocket.entities")
    hc_ws_err = types.ModuleType("homeconnect_websocket.errors")

    class _Access(Enum):
        NONE = "none"
        READ = "read"
        READ_WRITE = "readWrite"
        WRITE_ONLY = "writeOnly"

    class _Execution(Enum):
        NONE = "none"
        SELECT_ONLY = "selectonly"
        START_ONLY = "startonly"
        SELECT_AND_START = "selectandstart"

    class _AccessError(Exception):
        pass

    class _CodeResponsError(Exception):
        def __init__(self, code=500, resource="", message="error"):
            super().__init__(message)
            self.code = code
            self.resource = resource
            self.message = message

    class _NotConnectedError(Exception):
        pass

    hc_ws.HomeAppliance = object
    hc_ws.NotConnectedError = _NotConnectedError
    hc_ws.CodeResponsError = _CodeResponsError
    hc_ws_ent.Access = _Access
    hc_ws_ent.Execution = _Execution
    hc_ws_ent.Entity = object
    hc_ws_err.AccessError = _AccessError
    hc_ws_err.CodeResponsError = _CodeResponsError
    hc_ws_err.NotConnectedError = _NotConnectedError

    sys.modules["homeconnect_websocket"] = hc_ws
    sys.modules["homeconnect_websocket.entities"] = hc_ws_ent
    sys.modules["homeconnect_websocket.errors"] = hc_ws_err

if "homeassistant" not in sys.modules:
    _STUBBED = True
    for mod_name in (
        "aiohttp",
        "aiohttp.client_exceptions",
        "homeassistant",
        "homeassistant.core",
        "homeassistant.const",
        "homeassistant.exceptions",
        "homeassistant.helpers",
        "homeassistant.helpers.entity",
        "homeassistant.helpers.entity_platform",
        "homeassistant.helpers.service",
        "homeassistant.helpers.update_coordinator",
        "homeassistant.components",
        "homeassistant.components.binary_sensor",
        "homeassistant.components.button",
        "homeassistant.components.fan",
        "homeassistant.components.light",
        "homeassistant.components.number",
        "homeassistant.components.select",
        "homeassistant.components.sensor",
        "homeassistant.components.switch",
    ):
        sys.modules[mod_name] = types.ModuleType(mod_name)

    sys.modules["aiohttp.client_exceptions"].ClientConnectionResetError = ConnectionError

    class _Platform:
        BINARY_SENSOR = "binary_sensor"
        SENSOR = "sensor"
        SWITCH = "switch"
        SELECT = "select"
        BUTTON = "button"
        NUMBER = "number"
        LIGHT = "light"
        FAN = "fan"

    class _EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class _UnitOfTime:
        SECONDS = "s"
        HOURS = "h"

    class _AnyAttr:
        def __getattr__(self, name):
            return name.lower()

    _any = _AnyAttr()
    sys.modules["homeassistant.const"].Platform = _Platform
    sys.modules["homeassistant.const"].EntityCategory = _EntityCategory
    sys.modules["homeassistant.const"].UnitOfTime = _any
    sys.modules["homeassistant.const"].UnitOfVolume = _any
    sys.modules["homeassistant.const"].UnitOfTemperature = _any
    sys.modules["homeassistant.const"].UnitOfMass = _any
    sys.modules["homeassistant.const"].PERCENTAGE = "%"
    sys.modules["homeassistant.const"].REVOLUTIONS_PER_MINUTE = "rpm"
    sys.modules["homeassistant.const"].SIGNAL_STRENGTH_DECIBELS_MILLIWATT = "dBm"

    class _HomeAssistantError(Exception):
        def __init__(self, *args, **kwargs):
            super().__init__(*args)
            self.kwargs = kwargs

    class _ServiceValidationError(_HomeAssistantError):
        pass

    sys.modules["homeassistant.exceptions"].HomeAssistantError = _HomeAssistantError
    sys.modules["homeassistant.exceptions"].ServiceValidationError = _ServiceValidationError
    sys.modules["homeassistant.helpers.service"].async_extract_config_entry_ids = AsyncMock()

    @dataclass(frozen=True)
    class _EntityDescription:
        key: str
        translation_key: str | None = None
        entity_category: str | None = None
        entity_registry_enabled_default: bool = True
        device_class: str | None = None
        native_unit_of_measurement: str | None = None
        suggested_unit_of_measurement: str | None = None
        state_class: str | None = None
        options: list[str] | None = None
        mode: str | None = None
        native_max_value: float | None = None
        native_min_value: float | None = None
        native_step: float | None = None
        step: float | None = None
        min_value: float | None = None
        max_value: float | None = None
        icon: str | None = None

        def __init_subclass__(cls, *, frozen_or_thawed: bool = False, **kwargs):
            super().__init_subclass__(**kwargs)
            dataclass(frozen=True)(cls)

    class _BaseHAEntity:
        def __init__(self, *args, **kwargs):
            pass

        async def async_added_to_hass(self):
            pass

        def async_write_ha_state(self):
            pass

    class _CoordinatorEntity(_BaseHAEntity):
        pass

    sys.modules["homeassistant.helpers.entity"].Entity = _BaseHAEntity
    sys.modules["homeassistant.helpers.entity"].EntityDescription = _EntityDescription
    sys.modules["homeassistant.helpers.update_coordinator"].CoordinatorEntity = _CoordinatorEntity

    for comp, desc_cls, ent_cls in (
        ("binary_sensor", "BinarySensorEntityDescription", "BinarySensorEntity"),
        ("button", "ButtonEntityDescription", "ButtonEntity"),
        ("fan", "FanEntityDescription", "FanEntity"),
        ("light", "LightEntityDescription", "LightEntity"),
        ("number", "NumberEntityDescription", "NumberEntity"),
        ("select", "SelectEntityDescription", "SelectEntity"),
        ("sensor", "SensorEntityDescription", "SensorEntity"),
        ("switch", "SwitchEntityDescription", "SwitchEntity"),
    ):
        mod = sys.modules[f"homeassistant.components.{comp}"]
        setattr(mod, desc_cls, _EntityDescription)
        setattr(mod, ent_cls, type(ent_cls, (_BaseHAEntity,), {}))

    class _DummyEnum:
        DOOR = "door"
        PROBLEM = "problem"
        ENUM = "enum"
        DURATION = "duration"
        SIGNAL_STRENGTH = "signal_strength"
        TOTAL_INCREASING = "total_increasing"
        SWITCH = "switch"
        AUTO = "auto"
        BOX = "box"

    sys.modules["homeassistant.components.binary_sensor"].BinarySensorDeviceClass = _any
    sys.modules["homeassistant.components.sensor"].SensorDeviceClass = _any
    sys.modules["homeassistant.components.sensor"].SensorStateClass = _any
    sys.modules["homeassistant.components.switch"].SwitchDeviceClass = _any
    sys.modules["homeassistant.components.number"].NumberDeviceClass = _any
    sys.modules["homeassistant.components.number"].NumberMode = _any

if _STUBBED:
    pkg = types.ModuleType("custom_components.homeconnect_ws")
    pkg.__path__ = ["custom_components/homeconnect_ws"]
    sys.modules.setdefault("custom_components", types.ModuleType("custom_components"))
    sys.modules["custom_components"].__path__ = ["custom_components"]
    sys.modules["custom_components.homeconnect_ws"] = pkg

const = importlib.import_module("custom_components.homeconnect_ws.const")
helpers = importlib.import_module("custom_components.homeconnect_ws.helpers")
dishcare = importlib.import_module("custom_components.homeconnect_ws.entity_descriptions.dishcare")
common_desc = importlib.import_module("custom_components.homeconnect_ws.entity_descriptions.common")
select_mod = importlib.import_module("custom_components.homeconnect_ws.select")
sensor_mod = importlib.import_module("custom_components.homeconnect_ws.sensor")
switch_mod = importlib.import_module("custom_components.homeconnect_ws.switch")
button_mod = importlib.import_module("custom_components.homeconnect_ws.button")


class FakeWsEntity:
    def __init__(self, name, uid, value=None, access="readWrite", min_val=None, max_val=None, step=60):
        self.name = name
        self.uid = uid
        self.value = value
        self.available = True
        self.access = sys.modules["homeconnect_websocket.entities"].Access(access)
        self.min = min_val
        self.max = max_val
        self.step = step
        self.enum = None
        self.callbacks = []
        self.set_value = AsyncMock(side_effect=self._do_set)

    async def _do_set(self, val):
        access_enum = sys.modules["homeconnect_websocket.entities"].Access
        if self.access not in (access_enum.READ_WRITE, access_enum.WRITE_ONLY):
            raise sys.modules["homeconnect_websocket.errors"].AccessError("Not Writable")
        self.value = val

    def register_callback(self, cb):
        self.callbacks.append(cb)

    def unregister_callback(self, cb):
        if cb in self.callbacks:
            self.callbacks.remove(cb)


class FakeProgram:
    def __init__(self, name):
        self.name = name
        self.execution = sys.modules["homeconnect_websocket.entities"].Execution.SELECT_AND_START
        self.select = AsyncMock()
        self.start = AsyncMock()


class FakeRuntimeData:
    def __init__(self):
        self.appliance = MagicMock()
        self.appliance.info = {"deviceID": "295100397699004693", "type": "Dishwasher"}
        self.appliance.session = MagicMock(connected=True)
        self.appliance.selected_program = FakeProgram("Dishcare.Dishwasher.Program.MagicDaily")
        self.appliance.active_program = None
        self.appliance.entities = {
            "BSH.Common.Option.StartInRelative": FakeWsEntity(
                "BSH.Common.Option.StartInRelative", 0x022E, value=0, access="readWrite", min_val=0, max_val=86400
            ),
            "BSH.Common.Option.RemainingProgramTime": FakeWsEntity(
                "BSH.Common.Option.RemainingProgramTime", 0x0220, value=6600, access="read"
            ),
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled": FakeWsEntity(
                "BSH.Common.Option.SmartEnergyService.SmartStartEnabled", 0x0278, value=False
            ),
            "Dishcare.Dishwasher.Option.StorageFunction": FakeWsEntity(
                "Dishcare.Dishwasher.Option.StorageFunction", 0x140F, value=True
            ),
            "Dishcare.Dishwasher.Option.Pretreatment": FakeWsEntity(
                "Dishcare.Dishwasher.Option.Pretreatment", 0x141D, value=False
            ),
            "BSH.Common.Status.OperationState": FakeWsEntity(
                "BSH.Common.Status.OperationState", 0x0228, value="Ready", access="read"
            ),
            "BSH.Common.Event.ProgramFinished": FakeWsEntity(
                "BSH.Common.Event.ProgramFinished", 0x0217, value="Off", access="read"
            ),
            "BSH.Common.Root.ActiveProgram": FakeWsEntity(
                "BSH.Common.Root.ActiveProgram", 0x0100, value=None, access="readWrite"
            ),
        }
        self.device_info = {}
        self.coordinator = MagicMock(connected=True)
        self.smart_schedule_start = "22:00"
        self.smart_schedule_end = "06:00"
        self.delay_options_fn = None


class LocalDishwasherFeatureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rd = FakeRuntimeData()

    def test_smart_schedule_window_calculation(self):
        tz = timezone(timedelta(hours=8))
        self.assertEqual(
            25200,
            helpers.calculate_smart_schedule_delay(datetime(2026, 12, 15, 15, 0, tzinfo=tz), "22:00", "06:00"),
        )
        self.assertEqual(
            0,
            helpers.calculate_smart_schedule_delay(datetime(2026, 12, 15, 22, 30, tzinfo=tz), "22:00", "06:00"),
        )
        self.assertEqual(
            0,
            helpers.calculate_smart_schedule_delay(datetime(2026, 12, 16, 3, 0, tzinfo=tz), "22:00", "06:00"),
        )

    async def test_storage_function_and_smart_start_switches(self):
        storage_desc = next(
            d for d in dishcare.DISHCARE_ENTITY_DESCRIPTIONS["switch"] if d.key == "switch_storage_function"
        )
        storage_sw = switch_mod.HCSwitch(storage_desc, self.rd)
        self.assertTrue(storage_sw.available)
        self.assertTrue(storage_sw.is_on)
        await storage_sw.async_turn_off()
        self.assertFalse(storage_sw.is_on)
        await storage_sw.async_turn_on()
        self.assertTrue(storage_sw.is_on)

        smart_desc = next(
            d for d in common_desc.COMMON_ENTITY_DESCRIPTIONS["switch"] if d.key == "switch_smart_start_enabled"
        )
        smart_sw = switch_mod.HCSwitch(smart_desc, self.rd)
        self.assertTrue(smart_sw.available)
        self.assertFalse(smart_sw.is_on)
        await smart_sw.async_turn_on()
        self.assertTrue(smart_sw.is_on)

    async def test_dishwasher_5_mode_delay_and_start_button(self):
        desc = dishcare.generate_dishwasher_delayed_start(self.rd.appliance)
        self.assertIsNotNone(desc)
        sel = select_mod.HCDishwasherDelayedStart(desc, self.rd)
        await sel.async_added_to_hass()

        # Current state is strictly derived from dishwasher live data (StartInRelative=0 -> immediate)
        start_in_ent = self.rd.appliance.entities["BSH.Common.Option.StartInRelative"]
        smart_ent = self.rd.appliance.entities["BSH.Common.Option.SmartEnergyService.SmartStartEnabled"]
        self.assertEqual(const.DISHWASHER_DELAY_IMMEDIATE, sel.current_option)
        self.assertTrue(sel.available)
        self.assertEqual(
            ["smart_schedule", "immediate", "delay_1h", "delay_2h", "delay_4h"],
            sel.options,
        )

        # Select 2h delay -> writes 7200s directly to dishwasher; current_option reads live 7200s
        await sel.async_select_option(const.DISHWASHER_DELAY_2H)
        self.assertEqual(7200, start_in_ent.value)
        self.assertEqual(const.DISHWASHER_DELAY_2H, sel.current_option)

        # Start button starts directly without injecting hidden local overrides
        start_btn = button_mod.HCStartButton(
            MagicMock(key="button_start_program", entity="BSH.Common.Root.ActiveProgram", entities=None, extra_attributes=None, translation_key=None, available_access=()),
            self.rd,
        )
        await start_btn.async_press()
        self.rd.appliance.selected_program.start.assert_awaited_once_with()

        # Select 4h -> writes 14400s
        await sel.async_select_option(const.DISHWASHER_DELAY_4H)
        self.assertEqual(14400, start_in_ent.value)
        self.assertEqual(const.DISHWASHER_DELAY_4H, sel.current_option)

        # Select smart_schedule -> enables native SmartStartEnabled on dishwasher
        await sel.async_select_option(const.DISHWASHER_DELAY_SMART)
        self.assertTrue(smart_ent.value)
        self.assertEqual(const.DISHWASHER_DELAY_SMART, sel.current_option)

        # Immediate -> disables native SmartStartEnabled and writes 0s to StartInRelative
        await sel.async_select_option(const.DISHWASHER_DELAY_IMMEDIATE)
        self.assertFalse(smart_ent.value)
        self.assertEqual(0, start_in_ent.value)
        self.assertEqual(const.DISHWASHER_DELAY_IMMEDIATE, sel.current_option)

        # Dishwasher data is always source of truth (App sets 1h -> HA reads delay_1h immediately)
        start_in_ent.value = 3540
        self.assertEqual(const.DISHWASHER_DELAY_1H, sel.current_option)

        # App enables SmartStartEnabled -> HA reads smart_schedule immediately
        smart_ent.value = True
        self.assertEqual(const.DISHWASHER_DELAY_SMART, sel.current_option)

        # App sets custom delay (e.g. 3h) -> HA doesn't lie; returns None while attribute shows 10800
        smart_ent.value = False
        start_in_ent.value = 10800
        self.assertIsNone(sel.current_option)
        self.assertEqual(10800, sel.extra_state_attributes["appliance_start_in_seconds"])

    async def test_program_select_and_power_on_do_not_mutate_dishwasher_options(self):
        prog = FakeProgram("Dishcare.Dishwasher.Program.Eco50")
        self.rd.appliance.programs = {"Dishcare.Dishwasher.Program.Eco50": prog}
        self.rd.appliance.entities["BSH.Common.Root.SelectedProgram"] = FakeWsEntity(
            "BSH.Common.Root.SelectedProgram", 0x0101, value=None
        )
        self.rd.appliance.entities["BSH.Common.Setting.PowerState"] = FakeWsEntity(
            "BSH.Common.Setting.PowerState", 0x021B, value="Off"
        )
        storage_ent = self.rd.appliance.entities["Dishcare.Dishwasher.Option.StorageFunction"]
        smart_ent = self.rd.appliance.entities["BSH.Common.Option.SmartEnergyService.SmartStartEnabled"]
        storage_ent.value = True
        smart_ent.value = True

        # Selecting a program or powering on faithfully preserves whatever the dishwasher reports
        prog_desc = MagicMock(
            key="select_program",
            entity="BSH.Common.Root.SelectedProgram",
            entities=None,
            extra_attributes=None,
            translation_key=None,
            available_access=(),
            options=None,
            has_state_translation=False,
            mapping={"Dishcare.Dishwasher.Program.Eco50": "dishcare_dishwasher_program_eco50"},
        )
        prog_sel = select_mod.HCProgram(prog_desc, self.rd)
        await prog_sel.async_select_option("dishcare_dishwasher_program_eco50")
        prog.select.assert_awaited_once()
        self.assertTrue(storage_ent.value)
        self.assertTrue(smart_ent.value)

        power_desc = MagicMock(
            key="switch_power_state",
            entity="BSH.Common.Setting.PowerState",
            entities=None,
            extra_attributes=None,
            translation_key=None,
            available_access=(),
            value_mapping=("On", "Off"),
        )
        power_sw = switch_mod.HCSwitch(power_desc, self.rd)
        await power_sw.async_turn_on()
        self.assertEqual("On", self.rd.appliance.entities["BSH.Common.Setting.PowerState"].value)
        self.assertTrue(storage_ent.value)
        self.assertTrue(smart_ent.value)

    def test_program_duration_sensor(self):
        dur_desc = common_desc.COMMON_ENTITY_DESCRIPTIONS["program_duration"][0]
        dur = sensor_mod.HCProgramDuration(dur_desc, self.rd)
        self.assertTrue(dur.available)
        self.assertEqual("1:50", dur.native_value)
        attrs = dur.extra_state_attributes
        self.assertEqual(6600, attrs["seconds"])
        self.assertEqual(110, attrs["minutes"])
        self.assertEqual("1小时50分钟", attrs["formatted"])

        # Strictly reflects appliance data: when dishwasher reports None, sensor returns None
        self.rd.appliance.entities["BSH.Common.Option.RemainingProgramTime"].value = None
        self.assertIsNone(dur.native_value)

    async def test_readonly_half_load_shows_true_state_instead_of_unavailable(self):
        # Simulate DelayedStart state: HalfLoad is ON (True) on dishwasher, access=read (not editable)
        self.rd.appliance.entities["Dishcare.Dishwasher.Option.HalfLoad"] = FakeWsEntity(
            "Dishcare.Dishwasher.Option.HalfLoad", 0x1404, value=True, access="read"
        )
        half_desc = next(
            d for d in dishcare.DISHCARE_ENTITY_DESCRIPTIONS["switch"] if d.key == "switch_half_load"
        )
        half_sw = switch_mod.HCSwitch(half_desc, self.rd)
        self.assertTrue(half_sw.available)
        self.assertTrue(half_sw.is_on)
        self.assertFalse(half_sw.extra_state_attributes["editable"])
        with self.assertRaises(sys.modules["homeassistant.exceptions"].HomeAssistantError):
            await half_sw.async_turn_off()
        self.assertTrue(half_sw.is_on)

    def test_get_available_entities_registers_all_new_dishwasher_entities(self):
        ent_desc_mod = importlib.import_module("custom_components.homeconnect_ws.entity_descriptions")
        self.rd.appliance.programs = {}
        avail = ent_desc_mod.get_available_entities(self.rd.appliance)
        switch_keys = {d.key for d in avail["switch"]}
        self.assertIn("switch_storage_function", switch_keys)
        self.assertIn("switch_pretreatment", switch_keys)
        self.assertIn("switch_smart_start_enabled", switch_keys)
        self.assertEqual(
            ["select_dishwasher_delayed_start"],
            [d.key for d in avail["dishwasher_delayed_start"]],
        )
        self.assertEqual(
            ["sensor_program_duration"],
            [d.key for d in avail["program_duration"]],
        )


if __name__ == "__main__":
    unittest.main()
