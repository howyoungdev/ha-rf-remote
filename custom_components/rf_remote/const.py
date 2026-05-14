"""Constants for the RF Remote integration."""

from __future__ import annotations

DOMAIN = "rf_remote"

CONF_TRANSMITTER = "transmitter"
CONF_BUTTONS = "buttons"
CONF_SWITCHES = "switches"
CONF_FREQUENCY = "frequency"
CONF_TIMINGS = "timings"
CONF_REPEAT_COUNT = "repeat_count"
CONF_ON = "on"
CONF_OFF = "off"
CONF_NAME = "name"
CONF_ID = "id"

DEFAULT_FREQUENCY = 433_920_000
DEFAULT_REPEAT_COUNT = 3

MIN_FREQUENCY = 300_000_000
MAX_FREQUENCY = 1_000_000_000
