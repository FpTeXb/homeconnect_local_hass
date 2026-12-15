"""Sensor entities."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from aiohttp.client_exceptions import ClientConnectionResetError
from homeassistant.components.sensor import SensorEntity
from homeconnect_websocket import NotConnectedError

from .entity import HCEntity
from .helpers import create_entities

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import HCConfigEntry, HCData
    from .entity_descriptions.descriptions_definitions import HCSensorEntityDescription

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: HCConfigEntry,
    async_add_entites: AddEntitiesCallback,
) -> None:
    """Set up sensor platform."""
    entities = create_entities(
        {
            "sensor": HCSensor,
            "event_sensor": HCEventSensor,
            "active_program": HCActiveProgram,
            "program_duration": HCProgramDuration,
            "wifi": HCWiFI,
        },
        config_entry.runtime_data,
    )
    async_add_entites(entities)


class HCSensor(HCEntity, SensorEntity):
    """Sensor Entity."""

    entity_description: HCSensorEntityDescription

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

        if self._entity is not None and self._entity.enum:
            if self.entity_description.has_state_translation:
                self._attr_options = [str(value).lower() for value in self._entity.enum.values()]
            else:
                self._attr_options = [str(value) for value in self._entity.enum.values()]

    @property
    def native_value(self) -> int | float | str:
        if self._entity.value is None:
            return None
        if self._entity.enum and self.entity_description.has_state_translation:
            return str(self._entity.value).lower()
        return self._entity.value


class HCEventSensor(HCEntity, SensorEntity):
    """Event Sensor Entity."""

    entity_description: HCSensorEntityDescription

    @property
    def native_value(self) -> str:
        if self.entity_description.options:
            for entity, value in zip(self._entities, self.entity_description.options, strict=False):
                if (entity.enum is not None and entity.value in {"Present", "Confirmed"}) or (
                    entity.enum is None and bool(entity.value)
                ):
                    return value
        return self.entity_description.options[-1]

    @property
    def available(self) -> bool:
        return self._runtime_data.appliance.session.connected


class HCActiveProgram(HCSensor):
    """Active Program Sensor Entity."""

    entity_description: HCSensorEntityDescription

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._attr_options = list(entity_description.mapping.values())

    @property
    def native_value(self) -> str | None:
        if self._runtime_data.appliance.active_program:
            if self._runtime_data.appliance.active_program.name in self.entity_description.mapping:
                return self.entity_description.mapping[
                    self._runtime_data.appliance.active_program.name
                ]
            return self._runtime_data.appliance.active_program.name
        return None


class HCProgramDuration(HCEntity, SensorEntity):
    """Human-readable program duration sensor (H:MM) derived from RemainingProgramTime."""

    entity_description: HCSensorEntityDescription

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)
        self._last_duration_by_program: dict[str, int] = {}
        for extra_key in (
            "BSH.Common.Root.SelectedProgram",
            "BSH.Common.Root.ActiveProgram",
            "BSH.Common.Option.EstimatedTotalProgramTime",
            "BSH.Common.Option.Duration",
            "BSH.Common.Setting.PowerState",
        ):
            if extra_key in runtime_data.appliance.entities:
                self._entities.append(runtime_data.appliance.entities[extra_key])

    @property
    def available(self) -> bool:
        return (
            self._runtime_data.coordinator.connected
            or self._runtime_data.appliance.session.connected
        )

    def _get_program_and_seconds(self) -> tuple[str | None, int | None, bool]:
        appliance = self._runtime_data.appliance
        prog = appliance.active_program or appliance.selected_program
        prog_key = prog.name if prog else None

        for opt_key in (
            "BSH.Common.Option.RemainingProgramTime",
            "BSH.Common.Option.EstimatedTotalProgramTime",
            "BSH.Common.Option.Duration",
        ):
            hc_ent = appliance.entities.get(opt_key)
            if hc_ent is not None and isinstance(hc_ent.value, (int, float)) and hc_ent.value >= 0:
                seconds = int(hc_ent.value)
                if prog_key:
                    self._last_duration_by_program[prog_key] = seconds
                return prog_key, seconds, False

        if prog_key and prog_key in self._last_duration_by_program:
            return prog_key, self._last_duration_by_program[prog_key], True
        return prog_key, None, False

    @property
    def native_value(self) -> str | None:
        _, seconds, _ = self._get_program_and_seconds()
        if seconds is None:
            return None
        minutes = round(seconds / 60)
        hours, mins = divmod(minutes, 60)
        return f"{hours}:{mins:02d}"

    @property
    def extra_state_attributes(self) -> dict[str, int | str | bool | None]:
        prog_key, seconds, is_cached = self._get_program_and_seconds()
        if seconds is None:
            return {"program_key": prog_key, "is_cached": False}
        minutes = round(seconds / 60)
        hours, mins = divmod(minutes, 60)
        formatted = f"{hours}小时{mins:02d}分钟" if hours > 0 else f"{mins}分钟"
        return {
            "seconds": seconds,
            "minutes": minutes,
            "formatted": formatted,
            "program_key": prog_key,
            "is_cached": is_cached,
        }


class HCWiFI(HCEntity, SensorEntity):
    """WiFi signal Sensor Entity with push-like updates."""

    _attr_should_poll = True

    def __init__(
        self,
        entity_description: HCSensorEntityDescription,
        runtime_data: HCData,
    ) -> None:
        super().__init__(entity_description, runtime_data)

    async def async_update(self) -> None:
        try:
            network_info = await self._runtime_data.appliance.get_network_config()
            if network_info and isinstance(network_info, list) and "rssi" in network_info[0]:
                self._attr_native_value = network_info[0]["rssi"]
            else:
                _LOGGER.debug("WiFi update failed: unexpected response format: %s", network_info)
        except ClientConnectionResetError:
            _LOGGER.debug("WiFi update failed: Connection reset")
        except NotConnectedError:
            _LOGGER.debug("WiFi update failed: Not connected")
