"""Button platform for RF Remote — one entity per single-code command."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.radio_frequency import async_send_command
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from rf_protocols.commands import OOKCommand

from .const import (
    CONF_BUTTONS,
    CONF_FREQUENCY,
    CONF_ID,
    CONF_NAME,
    CONF_REPEAT_COUNT,
    CONF_TIMINGS,
    DEFAULT_REPEAT_COUNT,
)
from .entity import RfRemoteEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create a button entity for each configured single-code command."""
    async_add_entities(
        RfRemoteButton(entry, cfg) for cfg in entry.options.get(CONF_BUTTONS, [])
    )


class RfRemoteButton(RfRemoteEntity, ButtonEntity):
    """Sends one configured RF code on each press."""

    def __init__(self, entry: ConfigEntry, cfg: dict[str, Any]) -> None:
        super().__init__(entry, cfg[CONF_ID], cfg[CONF_NAME])
        self._cfg = cfg

    async def async_press(self) -> None:
        """Build an OOKCommand from the stored timings and transmit it."""
        cmd = OOKCommand(
            frequency=self._cfg[CONF_FREQUENCY],
            timings=list(self._cfg[CONF_TIMINGS]),
            repeat_count=self._cfg.get(CONF_REPEAT_COUNT, DEFAULT_REPEAT_COUNT),
        )
        await async_send_command(
            self.hass, self._transmitter_id, cmd, context=self._context
        )
