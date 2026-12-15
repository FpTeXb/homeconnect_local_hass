"""Select entities."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeconnect_websocket.entities import Access, Execution
from homeconnect_websocket.errors import AccessError, CodeResponsError, NotConnectedError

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
    async_disable_storage_by_default,
    calculate_smart_schedule_delay,
    create_entities,
    error_decorator,
)

_LOGGER = logging.getLogger(__name__)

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
            await async_disable_storage_by_default(self._runtime_data.appliance)
            await async_disable_storage_by_default(self._runtime_data.appliance, delay=0.5)
        elif selected_program.execution == Execution.START_ONLY:
            await selected_program.start()


class HCDishwasherDelayedStart(HCEntity, SelectEntity):
    """5-mode dishwasher delayed-start selector (smart schedule, immediate, +1h/+2h/+4h)."""

    entity_description: HCSelectEntityDescription
    _attr_should_poll = True

    def __init__(
        self,
        entity_description: HCSelectEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._entity._type = int  # noqa: SLF001 Force integer type for StartInRelative
        self._attr_options = list(DISHWASHER_DELAY_OPTIONS)
        self._current = DISHWASHER_DELAY_IMMEDIATE
        # Subscribe to SmartStartEnabled, OperationState, and ProgramFinished for 2-way sync
        for extra_key in (
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled",
            "BSH.Common.Status.OperationState",
            "BSH.Common.Event.ProgramFinished",
        ):
            if extra_key in runtime_data.appliance.entities:
                self._entities.append(runtime_data.appliance.entities[extra_key])
        self._sync_from_appliance()

    def _sync_from_appliance(self) -> None:
        """Sync selected preset from the appliance's current SmartStart/StartInRelative state."""
        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        if smart_ent is not None and smart_ent.value is True:
            self._current = DISHWASHER_DELAY_SMART
            return

        val = self._entity.value
        if val is None or (isinstance(val, (int, float)) and val <= 0):
            self._current = DISHWASHER_DELAY_IMMEDIATE
            return

        if isinstance(val, (int, float)):
            seconds = int(val)
            for preset, target in (
                (DISHWASHER_DELAY_1H, 3600),
                (DISHWASHER_DELAY_2H, 7200),
                (DISHWASHER_DELAY_4H, 14400),
            ):
                if abs(seconds - target) <= 300:
                    self._current = preset
                    return

    @property
    def available(self) -> bool:
        # Keep the selector accessible even while powered off or idle; delay is applied on Start.
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )

    @property
    def options(self) -> list[str]:
        return list(DISHWASHER_DELAY_OPTIONS)

    @property
    def current_option(self) -> str | None:
        return self._current

    def _calculate_delay_seconds(self, now: datetime | None = None) -> int:
        now = now or datetime.now().astimezone()
        if self._current == DISHWASHER_DELAY_SMART:
            delay = calculate_smart_schedule_delay(
                now,
                self._runtime_data.smart_schedule_start,
                self._runtime_data.smart_schedule_end,
            )
        else:
            delay = DISHWASHER_FIXED_DELAY_SECONDS.get(self._current, 0)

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

    def get_start_options(self, now: datetime | None = None) -> dict[int, int]:
        """Build the start options dict keyed by StartInRelative UID."""
        delay = self._calculate_delay_seconds(now)
        if delay > 0:
            return {self._entity.uid: delay}
        if self._entity.value:
            return {self._entity.uid: 0}
        return {}

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        now = datetime.now().astimezone()
        delay = self._calculate_delay_seconds(now)
        scheduled_start = (
            (now + timedelta(seconds=delay)).isoformat(timespec="minutes")
            if delay > 0
            else None
        )
        return {
            "option_key": self.entity_description.entity,
            "delay_seconds": delay,
            "appliance_start_in_seconds": self._entity.value,
            "scheduled_start_time": scheduled_start,
            "smart_schedule_window": (
                f"{self._runtime_data.smart_schedule_start}"
                f"-{self._runtime_data.smart_schedule_end}"
            ),
        }

    async def _async_push_to_appliance(self, option: str, delay: int) -> None:
        """Immediately push selected delay / SmartStart to the dishwasher over local WebSocket."""
        smart_ent = self._runtime_data.appliance.entities.get(
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled"
        )
        writable = (Access.READ_WRITE, Access.WRITE_ONLY)

        if option == DISHWASHER_DELAY_SMART:
            if smart_ent is not None and getattr(smart_ent, "access", None) in writable:
                with contextlib.suppress(AccessError, CodeResponsError, NotConnectedError):
                    await smart_ent.set_value(True)
            if delay > 0:
                try:
                    await self._entity.set_value(int(delay))
                except (AccessError, CodeResponsError, NotConnectedError) as exc:
                    _LOGGER.debug("Deferred StartInRelative=%s write until Start: %s", delay, exc)
            return

        # Fixed delay (1h/2h/4h) or immediate (0s): turn off native SmartStart first if enabled
        if (
            smart_ent is not None
            and smart_ent.value is True
            and getattr(smart_ent, "access", None) in writable
        ):
            with contextlib.suppress(AccessError, CodeResponsError, NotConnectedError):
                await smart_ent.set_value(False)

        try:
            await self._entity.set_value(int(delay))
        except (AccessError, CodeResponsError, NotConnectedError) as exc:
            _LOGGER.debug("Deferred StartInRelative=%s write until Start: %s", delay, exc)

    async def async_select_option(self, option: str) -> None:
        if option not in DISHWASHER_DELAY_OPTIONS:
            raise HomeAssistantError(f"Unsupported dishwasher delay option: {option}")
        self._current = option
        delay = self._calculate_delay_seconds()
        await self._async_push_to_appliance(option, delay)
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._runtime_data.delay_options_fn = self.get_start_options

    async def async_will_remove_from_hass(self) -> None:
        await super().async_will_remove_from_hass()
        if self._runtime_data.delay_options_fn == self.get_start_options:
            self._runtime_data.delay_options_fn = None

    async def callback(self, entity: Any) -> None:
        name = getattr(entity, "name", "")
        if (
            name == "BSH.Common.Event.ProgramFinished"
            and entity.value in {"Present", "Confirmed"}
        ) or (name == "BSH.Common.Status.OperationState" and entity.value == "Finished"):
            self._current = DISHWASHER_DELAY_IMMEDIATE
        elif name in (
            "BSH.Common.Option.StartInRelative",
            "BSH.Common.Option.SmartEnergyService.SmartStartEnabled",
        ):
            self._sync_from_appliance()
        await super().callback(entity)
