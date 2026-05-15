"""Config and options flow for RF Remote."""

from __future__ import annotations

import json
import uuid
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector
from homeassistant.setup import async_setup_component

from .const import (
    CONF_BUTTONS,
    CONF_FREQUENCY,
    CONF_ID,
    CONF_NAME,
    CONF_OFF,
    CONF_ON,
    CONF_REPEAT_COUNT,
    CONF_SWITCHES,
    CONF_TIMINGS,
    CONF_TRANSMITTER,
    DEFAULT_FREQUENCY,
    DEFAULT_REPEAT_COUNT,
    DOMAIN,
    MAX_FREQUENCY,
    MIN_FREQUENCY,
)


def _parse_timings(raw: Any) -> list[int]:
    """Parse a CSV or JSON string of microsecond timings into list[int].

    A pulse list alternates positive (mark) and negative (space) microseconds,
    matching the format expected by ``rf_protocols.commands.OOKCommand``.
    """
    if isinstance(raw, list):
        return [int(x) for x in raw]
    if not isinstance(raw, str) or not raw.strip():
        raise vol.Invalid("empty")
    text = raw.strip()
    if text.startswith("["):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise vol.Invalid(f"json: {err}") from err
        if not isinstance(data, list):
            raise vol.Invalid("not_a_list")
        return [int(x) for x in data]
    try:
        return [int(x.strip()) for x in text.replace("\n", ",").split(",") if x.strip()]
    except ValueError as err:
        raise vol.Invalid(f"not_int: {err}") from err


def _frequency_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_FREQUENCY,
            max=MAX_FREQUENCY,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement="Hz",
        )
    )


def _repeat_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=20,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _timings_selector() -> selector.TextSelector:
    return selector.TextSelector(selector.TextSelectorConfig(multiline=True))


FREQUENCY_PRESETS: list[selector.SelectOptionDict] = [
    selector.SelectOptionDict(value="315000000", label="315 MHz"),
    selector.SelectOptionDict(value="433000000", label="433 MHz"),
    selector.SelectOptionDict(value="433920000", label="433.92 MHz"),
    selector.SelectOptionDict(value="868000000", label="868 MHz"),
    selector.SelectOptionDict(value="915000000", label="915 MHz"),
]


class RfRemoteConfigFlow(ConfigFlow, domain=DOMAIN):
    """Two-step config flow: pick frequency, then name + compatible transmitter."""

    VERSION = 1

    def __init__(self) -> None:
        self._frequency: int = DEFAULT_FREQUENCY

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: pick the RF frequency this device transmits at."""
        try:
            import homeassistant.components.radio_frequency  # noqa: F401, PLC0415
        except ImportError:
            return self.async_abort(reason="rf_platform_missing")

        # Load the radio_frequency core component now so step 2 can query it.
        if "radio_frequency" not in self.hass.config.components:
            await async_setup_component(self.hass, "radio_frequency", {})

        if user_input is not None:
            self._frequency = int(user_input[CONF_FREQUENCY])
            return await self.async_step_transmitter()

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_FREQUENCY, default=str(DEFAULT_FREQUENCY)
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=FREQUENCY_PRESETS,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_transmitter(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: pick a name and a transmitter that supports the chosen frequency."""
        from homeassistant.components.radio_frequency import (  # noqa: PLC0415
            ModulationType,
            async_get_transmitters,
        )

        try:
            transmitters = async_get_transmitters(
                self.hass,
                frequency=self._frequency,
                modulation=ModulationType.OOK,
            )
        except HomeAssistantError:
            transmitters = []

        if not transmitters:
            return self.async_abort(reason="no_transmitter")

        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_TRANSMITTER]}_{user_input[CONF_NAME]}"
            )
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=user_input[CONF_NAME],
                data={
                    CONF_NAME: user_input[CONF_NAME],
                    CONF_TRANSMITTER: user_input[CONF_TRANSMITTER],
                    CONF_FREQUENCY: self._frequency,
                },
                options={CONF_BUTTONS: [], CONF_SWITCHES: []},
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_TRANSMITTER): selector.EntitySelector(
                    selector.EntitySelectorConfig(include_entities=list(transmitters))
                ),
            }
        )
        return self.async_show_form(
            step_id="transmitter",
            data_schema=schema,
            description_placeholders={
                "frequency_mhz": f"{self._frequency / 1_000_000:g}"
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow that manages commands for this entry."""
        return RfRemoteOptionsFlow(entry)


class RfRemoteOptionsFlow(OptionsFlow):
    """Add, remove, and persist button/switch commands on an entry."""

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._options: dict[str, list[dict[str, Any]]] = {
            CONF_BUTTONS: [dict(b) for b in entry.options.get(CONF_BUTTONS, [])],
            CONF_SWITCHES: [dict(s) for s in entry.options.get(CONF_SWITCHES, [])],
        }

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the top-level menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["add_button", "add_switch", "remove", "save"],
        )

    async def async_step_add_button(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a single-code button entity."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                timings = _parse_timings(user_input[CONF_TIMINGS])
            except vol.Invalid:
                errors[CONF_TIMINGS] = "invalid_timings"
            else:
                self._options[CONF_BUTTONS].append(
                    {
                        CONF_ID: uuid.uuid4().hex,
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_FREQUENCY: int(user_input[CONF_FREQUENCY]),
                        CONF_TIMINGS: timings,
                        CONF_REPEAT_COUNT: int(user_input[CONF_REPEAT_COUNT]),
                    }
                )
                return await self.async_step_init()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(
                    CONF_FREQUENCY,
                    default=self._entry.data.get(CONF_FREQUENCY, DEFAULT_FREQUENCY),
                ): _frequency_selector(),
                vol.Required(CONF_TIMINGS): _timings_selector(),
                vol.Required(
                    CONF_REPEAT_COUNT, default=DEFAULT_REPEAT_COUNT
                ): _repeat_selector(),
            }
        )
        return self.async_show_form(
            step_id="add_button", data_schema=schema, errors=errors
        )

    async def async_step_add_switch(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a switch entity with separate on and off codes."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                on_timings = _parse_timings(user_input["on_timings"])
                off_timings = _parse_timings(user_input["off_timings"])
            except vol.Invalid:
                errors["base"] = "invalid_timings"
            else:
                code_meta = {
                    CONF_FREQUENCY: int(user_input[CONF_FREQUENCY]),
                    CONF_REPEAT_COUNT: int(user_input[CONF_REPEAT_COUNT]),
                }
                self._options[CONF_SWITCHES].append(
                    {
                        CONF_ID: uuid.uuid4().hex,
                        CONF_NAME: user_input[CONF_NAME],
                        CONF_ON: {**code_meta, CONF_TIMINGS: on_timings},
                        CONF_OFF: {**code_meta, CONF_TIMINGS: off_timings},
                    }
                )
                return await self.async_step_init()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(
                    CONF_FREQUENCY,
                    default=self._entry.data.get(CONF_FREQUENCY, DEFAULT_FREQUENCY),
                ): _frequency_selector(),
                vol.Required("on_timings"): _timings_selector(),
                vol.Required("off_timings"): _timings_selector(),
                vol.Required(
                    CONF_REPEAT_COUNT, default=DEFAULT_REPEAT_COUNT
                ): _repeat_selector(),
            }
        )
        return self.async_show_form(
            step_id="add_switch", data_schema=schema, errors=errors
        )

    async def async_step_remove(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove a configured command."""
        items: list[tuple[str, str, str]] = []
        for btn in self._options[CONF_BUTTONS]:
            items.append((btn[CONF_ID], "button", btn[CONF_NAME]))
        for sw in self._options[CONF_SWITCHES]:
            items.append((sw[CONF_ID], "switch", sw[CONF_NAME]))

        if not items:
            return await self.async_step_init()

        if user_input is not None:
            target = user_input["target"]
            self._options[CONF_BUTTONS] = [
                b for b in self._options[CONF_BUTTONS] if b[CONF_ID] != target
            ]
            self._options[CONF_SWITCHES] = [
                s for s in self._options[CONF_SWITCHES] if s[CONF_ID] != target
            ]
            return await self.async_step_init()

        options = [
            selector.SelectOptionDict(value=cid, label=f"[{kind}] {name}")
            for cid, kind, name in items
        ]
        schema = vol.Schema(
            {
                vol.Required("target"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="remove", data_schema=schema)

    async def async_step_save(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Persist all pending changes."""
        return self.async_create_entry(title="", data=self._options)
