"""Switch platform for RF Remote — one entity per on/off code pair."""

from __future__ import annotations

from typing import Any

from homeassistant.components.radio_frequency import async_send_command
from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from rf_protocols.commands import OOKCommand

from .const import (
    CONF_FREQUENCY,
    CONF_ID,
    CONF_NAME,
    CONF_OFF,
    CONF_ON,
    CONF_REPEAT_COUNT,
    CONF_SWITCHES,
    CONF_TIMINGS,
    DEFAULT_REPEAT_COUNT,
)
from .entity import RfRemoteEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create a switch entity for each configured on/off pair."""
    async_add_entities(
        RfRemoteSwitch(entry, cfg) for cfg in entry.options.get(CONF_SWITCHES, [])
    )


class RfRemoteSwitch(RfRemoteEntity, RestoreEntity, SwitchEntity):
    """Sends one code on turn_on and another on turn_off; assumed-state."""

    def __init__(self, entry: ConfigEntry, cfg: dict[str, Any]) -> None:
        super().__init__(entry, cfg[CONF_ID], cfg[CONF_NAME])
        self._cfg = cfg
        self._attr_is_on = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None:
            self._attr_is_on = last_state.state == STATE_ON

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send(self._cfg[CONF_ON])
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(self._cfg[CONF_OFF])
        self._attr_is_on = False
        self.async_write_ha_state()

    async def _send(self, code: dict[str, Any]) -> None:
        cmd = OOKCommand(
            frequency=code[CONF_FREQUENCY],
            timings=list(code[CONF_TIMINGS]),
            repeat_count=code.get(CONF_REPEAT_COUNT, DEFAULT_REPEAT_COUNT),
        )
        await async_send_command(
            self.hass, self._transmitter_id, cmd, context=self._context
        )
