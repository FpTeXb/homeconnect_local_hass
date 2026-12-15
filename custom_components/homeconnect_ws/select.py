"""Select entities."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeconnect_websocket.entities import Access, Execution
from homeconnect_websocket.errors import AccessError, CodeResponsError

from .const import (
    DISHWASHER_DELAY_1H,
    DISHWASHER_DELAY_2H,
    DISHWASHER_DELAY_4H,
    DISHWASHER_DELAY_IMMEDIATE,
    DISHWASHER_DELAY_OPTIONS,
    DISHWASHER_DELAY_SMART,
    DISHWASHER_FIXED_DELAY_SECONDS,
)
from .entity import HCEntity
from .helpers import (
    calculate_smart_schedule_delay,
    create_entities,
    entity_is_available,
    error_decorator,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback
    from homeconnect_websocket.entities import SelectedProgram

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCSelectEntityDescription
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up select platform."""
    entities = create_entities(
        {
            "select": HCSelect,
            "program": HCProgram,
            "dishwasher_delayed_start": HCDishwasherDelayedStart,
        },
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCSelect(HCEntity, SelectEntity):
    """Select Entity."""

    entity_description: HCSelectEntityDescription
    _rev_options: dict[str, str]

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

        self._rev_options = {}
        if entity_description.options:
            self._attr_options = entity_description.options
        elif self._entity.enum:
            self._attr_options = []
            if self.entity_description.has_state_translation:
                for value in self._entity.enum.values():
                    self._attr_options.append(str(value).lower())
            else:
                for value in self._entity.enum.values():
                    self._attr_options.append(str(value))

        if self.entity_description.has_state_translation and self._entity.enum:
            for value in self._entity.enum.values():
                self._rev_options[str(value).lower()] = value

    @property
    def current_option(self) -> str:
        if self.entity_description.has_state_translation:
            value = str(self._entity.value).lower()
            if value in self._attr_options:
                return value
        value = str(self._entity.value)
        if value in self._attr_options:
            return value
        return None

    @error_decorator
    async def async_select_option(self, option: str) -> None:
        if self._rev_options:
            option = self._rev_options[option]
        await self._entity.set_value(option)


class HCProgram(HCSelect):
    """Program select Entity."""

    _entity: SelectedProgram

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._programs = entity_description.mapping
        self._rev_programs = {value: key for key, value in self._programs.items()}

    @property
    def options(self) -> list[str] | None:
        return list(self._programs.values())

    @property
    def current_option(self) -> list[str] | None:
        if self._runtime_data.appliance.selected_program:
            if self._runtime_data.appliance.selected_program.name in self._programs:
                return self._programs[self._runtime_data.appliance.selected_program.name]
            return self._runtime_data.appliance.selected_program.name
        return None

    @error_decorator
    async def async_select_option(self, option: str) -> None:
        selected_program = self._runtime_data.appliance.programs[self._rev_programs[option]]
        if selected_program.execution in (Execution.SELECT_ONLY, Execution.SELECT_AND_START):
            await selected_program.select()
        elif selected_program.execution == Execution.START_ONLY:
            await selected_program.start()


class HCDishwasherDelayedStart(HCEntity, SelectEntity):
    """5-mode dishwasher delayed-start selector strictly reflecting live appliance state."""

    entity_description: HCSelectEntityDescription

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._entity._type = int  # noqa: SLF001 Force integer type for StartInRelative
        self._attr_options = list(DISHWASHER_DELAY_OPTIONS)
        for extra_key in (
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled",
            "BSH.Common.Root.SelectedProgram",
            "BSH.Common.Status.OperationState",
        ):
            if extra_key in runtime_data.appliance.entities:
                self._entities.append(runtime_data.appliance.entities[extra_key])

    @property
    def available(self) -> bool:
        if super().available:
            return True
        conn = (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )
        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        return bool(
            conn
            and smart_ent is not None
            and entity_is_available(smart_ent, self.entity_description.available_access)
        )

    @property
    def options(self) -> list[str]:
        return list(DISHWASHER_DELAY_OPTIONS)

    @property
    def current_option(self) -> str | None:
        """Always derive current option directly from the dishwasher's live state."""
        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        if smart_ent is not None and smart_ent.value is True:
            return DISHWASHER_DELAY_SMART

        val = self._entity.value
        if val is None:
            return None
        if isinstance(val, (int, float)):
            seconds = int(val)
            if seconds <= 0:
                return DISHWASHER_DELAY_IMMEDIATE
            for preset, target in (
                (DISHWASHER_DELAY_1H, 3600),
                (DISHWASHER_DELAY_2H, 7200),
                (DISHWASHER_DELAY_4H, 14400),
            ):
                if abs(seconds - target) <= 600:
                    return preset
        return None

    def _calculate_delay_seconds(self, option: str, now: datetime | None = None) -> int:
        now = now or datetime.now().astimezone()
        if option == DISHWASHER_DELAY_SMART:
            delay = calculate_smart_schedule_delay(
                now,
                self._runtime_data.smart_schedule_start,
                self._runtime_data.smart_schedule_end,
            )
        else:
            delay = DISHWASHER_FIXED_DELAY_SECONDS.get(option, 0)

        if delay <= 0:
            return 0

        step = getattr(self._entity, "step", None)
        step = step if step and step > 0 else 60
        delay = int(round(delay / step) * step)

        opt_min = getattr(self._entity, "min", None)
        opt_max = getattr(self._entity, "max", None)
        if opt_min is not None and delay < opt_min:
            delay = int(opt_min)
        if opt_max is not None and delay > opt_max:
            delay = int(opt_max)
        return max(0, int(delay))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        val = self._entity.value
        seconds = int(val) if isinstance(val, (int, float)) and val > 0 else 0
        now = datetime.now().astimezone()
        scheduled_start = (
            (now + timedelta(seconds=seconds)).isoformat(timespec="minutes")
            if seconds > 0
            else None
        )
        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        return {
            "option_key": self.entity_description.entity,
            "appliance_start_in_seconds": val,
            "smart_start_enabled": bool(smart_ent.value) if smart_ent is not None else None,
            "scheduled_start_time": scheduled_start,
            "smart_schedule_window": (
                f"{self._runtime_data.smart_schedule_start}"
                f"-{self._runtime_data.smart_schedule_end}"
            ),
        }

    @error_decorator
    async def async_select_option(self, option: str) -> None:
        if option not in DISHWASHER_DELAY_OPTIONS:
            raise HomeAssistantError(f"Unsupported dishwasher delay option: {option}")

        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        writable = (Access.READ_WRITE, Access.WRITE_ONLY)
        delay = self._calculate_delay_seconds(option)

        if option == DISHWASHER_DELAY_SMART:
            if smart_ent is not None and getattr(smart_ent, "access", None) in writable:
                await smart_ent.set_value(True)
                if delay > 0 and getattr(self._entity, "access", None) in writable:
                    with contextlib.suppress(AccessError, CodeResponsError):
                        await self._entity.set_value(int(delay))
                return
            await self._entity.set_value(int(delay))
            return

        if (
            smart_ent is not None
            and smart_ent.value is True
            and getattr(smart_ent, "access", None) in writable
        ):
            await smart_ent.set_value(False)

        await self._entity.set_value(int(delay))
