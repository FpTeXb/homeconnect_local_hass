"""Constants."""

from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "homeconnect_ws"
PLATFORMS: Final = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.LIGHT,
    Platform.FAN,
]

CONF_PSK: Final = "psk"
CONF_AES_IV: Final = "aes_iv"
CONF_FILE: Final = "file"
CONF_MANUAL_HOST: Final = "manual_host"
CONF_DESCRIPTION_FILENAME: Final = "description_filename"
CONF_FEATURE_FILENAME: Final = "feature_filename"
CONF_APPLIANCE_INFO: Final = "appliance_info"
CONF_DEV_OVERRIDE_HOST: Final = "override_host"
CONF_DEV_OVERRIDE_PSK: Final = "override_psk"

CONF_SMART_SCHEDULE_START: Final = "smart_schedule_start"
CONF_SMART_SCHEDULE_START_DEFAULT: Final = "22:00"
CONF_SMART_SCHEDULE_END: Final = "smart_schedule_end"
CONF_SMART_SCHEDULE_END_DEFAULT: Final = "06:00"

DISHWASHER_DELAY_SMART: Final = "smart_schedule"
DISHWASHER_DELAY_IMMEDIATE: Final = "immediate"
DISHWASHER_DELAY_1H: Final = "delay_1h"
DISHWASHER_DELAY_2H: Final = "delay_2h"
DISHWASHER_DELAY_4H: Final = "delay_4h"
DISHWASHER_DELAY_OPTIONS: Final[tuple[str, ...]] = (
    DISHWASHER_DELAY_SMART,
    DISHWASHER_DELAY_IMMEDIATE,
    DISHWASHER_DELAY_1H,
    DISHWASHER_DELAY_2H,
    DISHWASHER_DELAY_4H,
)
DISHWASHER_FIXED_DELAY_SECONDS: Final[dict[str, int]] = {
    DISHWASHER_DELAY_IMMEDIATE: 0,
    DISHWASHER_DELAY_1H: 3600,
    DISHWASHER_DELAY_2H: 7200,
    DISHWASHER_DELAY_4H: 14400,
}

MAX_RECONECT_TIME: Final = 300
