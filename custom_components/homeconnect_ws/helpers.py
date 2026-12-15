"""Helper functions."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, time, timedelta
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.service import async_extract_config_entry_ids
from homeconnect_websocket.entities import Access
from homeconnect_websocket.errors import AccessError, CodeResponsError, NotConnectedError

from .const import (
    CONF_SMART_SCHEDULE_END_DEFAULT,
    CONF_SMART_SCHEDULE_START_DEFAULT,
    DOMAIN,
)

if TYPE_CHECKING:
    import re
    from collections.abc import Callable, Coroutine

    from homeassistant.core import HomeAssistant, ServiceCall
    from homeconnect_websocket import HomeAppliance
    from homeconnect_websocket.entities import Access
    from homeconnect_websocket.entities import Entity as HcEntity

    from . import HCConfigEntry, HCData
    from .entity import HCEntity

_LOGGER = logging.getLogger(__name__)


def create_entities(
    entities_classes: dict[str, type[HCEntity]], runtime_data: HCData
) -> set[HCEntity]:
    """Create entities from entity_descriptions."""
    entities = set()
    for entity_key, entity_class in entities_classes.items():
        if entity_key in runtime_data.available_entity_descriptions:
            for entity_description in runtime_data.available_entity_descriptions[entity_key]:
                _LOGGER.debug("Creating Entity %s", entity_description.key)
                try:
                    entity = entity_class(
                        entity_description=entity_description, runtime_data=runtime_data
                    )
                except Exception:
                    _LOGGER.exception("Failed to create Entity %s", entity_description.key)
                else:
                    entities.add(entity)
    return entities


def merge_dicts(*args: dict[str, list]) -> dict[str, list]:
    """Merge multiple dictionaries of type dict[str, list]."""
    out_dict: dict[str, list] = {}
    for in_dict in args:
        for key, value in in_dict.items():
            if key not in out_dict:
                out_dict[key] = value
            else:
                out_dict[key].extend(value)
    return out_dict


@dataclass
class EntityMatch:
    """Returned by get_entities_from_regex."""

    entity: str
    groups: tuple[str]


def get_entities_from_regex(appliance: HomeAppliance, pattern: re.Pattern) -> list[EntityMatch]:
    """Get all entities matching the pattern."""
    return [
        EntityMatch(entity=entity, groups=match.groups())
        for entity in appliance.entities
        if (match := pattern.match(entity))
    ]


def get_groups_from_regex(appliance: HomeAppliance, pattern: re.Pattern) -> set[tuple[str]]:
    """Get all regex groups matching the pattern."""
    groups = set()
    for entity in appliance.entities:
        if (match := pattern.match(entity)) and match.groups() not in groups:
            groups.add(match.groups())
    return groups


async def get_config_entry_from_call(
    hass: HomeAssistant, service_call: ServiceCall
) -> HCConfigEntry | None:
    """Get the config entry from a service call."""
    config_entry_ids = await async_extract_config_entry_ids(service_call)
    for config_entry_id in config_entry_ids:
        config_entry = hass.config_entries.async_get_entry(config_entry_id)
        if config_entry.domain == DOMAIN:
            return config_entry
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_appliance")


def entity_is_available(entity: HcEntity, available_access: tuple[Access]) -> bool:
    """Check is HC entity is available."""
    available = True
    if hasattr(entity, "available"):
        available &= entity.available

    if hasattr(entity, "access"):
        available &= entity.access in available_access
    return available


def error_decorator[T](func: Callable[..., Coroutine[T]]) -> Callable[..., Coroutine[T]]:
    """Catches HomeConnect Errors and raise HomeAssistantError."""

    async def wrap(*args: Any, **kwargs: Any) -> Any:
        try:
            return await func(*args, **kwargs)
        except AccessError:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="access_error",
            ) from None
        except CodeResponsError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="code_respons",
                translation_placeholders={"message": exc.message},
            ) from None
        except NotConnectedError:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_connected",
            ) from None

    return wrap


def _parse_hhmm(value: str | None, fallback: str) -> time:
    """Parse an HH:MM string into a time object, falling back on invalid input."""
    for candidate in (value, fallback):
        if isinstance(candidate, str):
            match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", candidate)
            if match:
                hour, minute = int(match.group(1)), int(match.group(2))
                second = int(match.group(3)) if match.group(3) else 0
                if 0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59:
                    return time(hour=hour, minute=minute, second=second)
    return time(hour=22, minute=0)


def calculate_smart_schedule_delay(
    now: datetime,
    start_str: str | None = CONF_SMART_SCHEDULE_START_DEFAULT,
    end_str: str | None = CONF_SMART_SCHEDULE_END_DEFAULT,
) -> int:
    """Return delay in seconds until the smart schedule start window."""
    start_t = _parse_hhmm(start_str, CONF_SMART_SCHEDULE_START_DEFAULT)
    end_t = _parse_hhmm(end_str, CONF_SMART_SCHEDULE_END_DEFAULT)
    now_t = now.timetz().replace(tzinfo=None)

    if start_t > end_t:
        # Overnight window (e.g. 22:00 -> 06:00)
        if now_t >= start_t or now_t < end_t:
            return 0
    elif start_t < end_t:
        # Daytime window (e.g. 10:00 -> 15:00)
        if start_t <= now_t < end_t:
            return 0

    target = now.replace(
        hour=start_t.hour,
        minute=start_t.minute,
        second=start_t.second,
        microsecond=0,
    )
    if target <= now:
        target += timedelta(days=1)
    return max(0, int(round((target - now).total_seconds())))


async def async_disable_storage_by_default(
    appliance: HomeAppliance, delay: float = 0.0
) -> None:
    """Turn off StorageFunction and SmartStartEnabled by default when idle."""
    if delay > 0:
        await asyncio.sleep(delay)
    if appliance.active_program is not None:
        return
    for option_key in (
        "Dishcare.Dishwasher.Option.StorageFunction",
        "BSH.Common.Option.SmartEnergyService.SmartStartEnabled",
    ):
        option = appliance.entities.get(option_key)
        if option is None:
            continue
        if not getattr(option, "available", True):
            continue
        if getattr(option, "access", None) not in (Access.READ_WRITE, Access.WRITE_ONLY):
            continue
        if option.value is True:
            with contextlib.suppress(AccessError, CodeResponsError, NotConnectedError):
                await option.set_value(False)
