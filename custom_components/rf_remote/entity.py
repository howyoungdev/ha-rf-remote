"""Shared entity base for RF Remote."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONF_TRANSMITTER, DOMAIN


class RfRemoteEntity(Entity):
    """Base entity for RF Remote button/switch entities."""

    _attr_has_entity_name = True
    _attr_assumed_state = True
    _attr_should_poll = False

    def __init__(
        self,
        entry: ConfigEntry,
        command_id: str,
        command_name: str,
    ) -> None:
        """Initialise the entity from its config entry slot."""
        self._entry = entry
        self._transmitter_id: str = entry.data[CONF_TRANSMITTER]
        self._attr_unique_id = f"{entry.entry_id}_{command_id}"
        self._attr_name = command_name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="RF Remote",
        )

    @callback
    def _update_availability(self, state) -> None:
        self._attr_available = (
            state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to transmitter state so the entity tracks its availability."""
        await super().async_added_to_hass()

        self._update_availability(self.hass.states.get(self._transmitter_id))

        @callback
        def _handle_change(event: Event[EventStateChangedData]) -> None:
            self._update_availability(event.data["new_state"])
            self.async_write_ha_state()

        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self._transmitter_id], _handle_change
            )
        )
