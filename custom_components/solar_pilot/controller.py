"""Home Assistant adapter. Uses existing entities, never Tesla credentials."""
from __future__ import annotations

import asyncio
from dataclasses import asdict, replace
from datetime import timedelta
from zoneinfo import ZoneInfo
import math

from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .source_config import display_sources, validate_mapping, LEARNING_DEFAULTS, LEARNING_LABELS, DISPLAY_LABELS, ENTITY_ID
from .const import DOMAIN, ENTITY_DEFAULTS, ENTITY_LABELS, MODES
from .executor import Command, Executor, plan
from .model import Settings, Snapshot, decide, decide_house, without_retired_settings, ChargingState, charging_state, consumption_comparison
from .grid_forecast import GridForecast
from .price_forecast import PriceForecast
from .planner_tracker import PlannerTracker
from .ev_wake import vehicle_confirmed
from .planner_control import apply_house_plan
from .day_budget import DayBudgetTracker
from .annual_tracker import AnnualEnergyTracker
from .consumption_tracker import ConsumptionTracker


class Controller:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        config = {**entry.data, **entry.options}
        self.entities = {k:v for k,v in config["entities"].items() if k != "legacy_automation"}
        self.settings = Settings(**without_retired_settings(config.get("settings", {})))
        self.grid_forecast = GridForecast()
        self.price_forecast = PriceForecast(config.get("energyforecast_token", ""))
        self.planner = PlannerTracker()
        self.energy_control = None
        self.charging_state = ChargingState()
        self.mode = "observe"
        self.pause_release_pending = False
        self.immediate_return_mode = "observe"
        self.immediate_stop_requested = False
        self.executor = Executor(self._send)
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.lock = asyncio.Lock()
        self.listeners = set()
        self.output_entities = {}
        self.decision = None
        self.snapshot = None
        self.updated = None
        self.adapter_error = None
        self._stopping = False
        self._saved_payload = None
        self.last_car_soc = None
        self.last_car_seen = None
        self.last_car_limit = None
        self.car_wake = {}
        self.consumption = ConsumptionTracker(hass, entry, self.entities, self.settings, self.publish)
        self.annual_energy = AnnualEnergyTracker(self)
        self.day_budget = DayBudgetTracker(hass, entry, self.entities, self.settings, self.publish)

    def state(self, key):
        state = self.hass.states.get(self.entities[key])
        if state is None or state.state in ("unknown", "unavailable") or state.attributes.get("restored"):
            return None
        return state

    def age(self, key, now):
        state = self.state(key)
        stamp = getattr(state, "last_reported", None) if state else None
        return max(0, now - stamp.timestamp()) if stamp else math.inf

    def number(self, key, energy=False):
        state = self.state(key)
        if state is None:
            return None
        try:
            value = float(state.state)
        except (ValueError, TypeError):
            return None
        if not math.isfinite(value):
            return None
        unit = state.attributes.get("unit_of_measurement")
        if key in ("house_soc", "car_soc", "car_limit"):
            return value if unit == "%" else None
        if key == "car_current":
            return value if unit == "A" else None
        if energy:
            return value / 1000 if unit == "Wh" else value if unit == "kWh" else None
        return value * 1000 if unit == "kW" else value if unit == "W" else None

    def boolean(self, key):
        state = self.state(key)
        return state.state == "on" if state and state.state in ("on", "off") else None

    def battery_minimum_soc(self):
        sources = display_sources(self.entities, self.entry.options.get("display_sources"))
        state = self.hass.states.get(sources["battery_min_soc"])
        if not state or state.state in ("unknown", "unavailable") or state.attributes.get("restored") or state.attributes.get("unit_of_measurement") != "%":
            return None
        try:
            value = float(state.state)
            return value if math.isfinite(value) and 0 <= value <= 100 else None
        except (ValueError, TypeError):
            return None

    def read(self):
        now = dt_util.utcnow().timestamp()
        sun = self.state("sun")
        daylight = (sun.state == "above_horizon" if sun and sun.state in ("above_horizon", "below_horizon") else None)
        setting = dt_util.parse_datetime(sun.attributes.get("next_setting", "")) if sun else None
        hours_left = max(0, (setting.timestamp() - now) / 3600) if setting else None
        forecast_state = self.state("forecast_updated")
        forecast_updated = dt_util.parse_datetime(forecast_state.state) if forecast_state else None
        forecast_age = now - forecast_updated.timestamp() if forecast_updated else math.inf
        home = self.state("car_home")
        charging_state = self.state("car_charge")
        grid = self.number("grid_power")
        battery = self.number("battery_power")
        if grid is not None and not self.settings.grid_export_positive:
            grid = -grid
        if battery is not None and not self.settings.battery_charge_positive:
            battery = -battery
        return Snapshot(
            now=now, daylight=daylight, hours_left=hours_left,
            house_soc=self.number("house_soc"), house_soc_age=self.age("house_soc", now),
            pv_w=self.number("pv_power"), grid_export_w=grid,
            battery_charge_w=battery, wallbox_w=self.number("wallbox_power"),
            meter_age=max(self.age(k, now) for k in ("pv_power", "grid_power", "battery_power", "wallbox_power")),
            forecast_kwh=self.number("forecast", energy=True), forecast_age=forecast_age,
            car_soc=self.number("car_soc"), car_limit=self.number("car_limit"),
            car_age=max(self.age(k, now) for k in ("car_soc", "car_limit", "car_cable", "car_online")),
            at_home=bool(home and home.state == "home"),
            cable=self.boolean("car_cable") is True,
            wallbox_enabled=self.boolean("wallbox_enabled") is True,
            online=self.boolean("car_online") is True,
            charging=self.boolean("car_charge"),
            charge_changed_age=max(0, now - charging_state.last_changed.timestamp()) if charging_state else 0,
            car_current=self.number("car_current"),
            current_discharge_w=self.number("discharge_limit"),
            grid_charge_enabled=self.boolean("grid_charge"),
            location_age=self.age("car_home", now),
            grid_hold=self.grid_forecast.status(now, self.settings)["hold"],
            battery_min_soc=self.battery_minimum_soc(),
        )

    async def async_start(self):
        saved = await self.store.async_load() or {}
        self.immediate_return_mode = saved.get("immediate_return_mode", "observe")
        if self.immediate_return_mode not in MODES or self.immediate_return_mode == "charge_now":
            self.immediate_return_mode = "observe"
        self.pause_release_pending = saved.get("pause_release_pending") is True
        self.immediate_stop_requested = saved.get("immediate_stop_requested") is True
        self.last_car_soc = saved.get("last_car_soc")
        self.last_car_seen = saved.get("last_car_seen")
        self.last_car_limit = saved.get("last_car_limit")
        self.car_wake = saved.get("car_wake", {})
        self.mode = saved.get("mode", "observe")
        if self.mode == "charge_minimum":
            self.mode = "auto"
        if self.immediate_return_mode == "charge_minimum":
            self.immediate_return_mode = "auto"
        if self.mode not in MODES:
            self.mode = "observe"
        flags = saved.get("charging_state", {})
        self.charging_state = ChargingState(flags.get("minimum_active") is True, flags.get("storage_active") is True)
        self.executor.baselines = saved.get("baselines", {})
        self.executor.owned = saved.get("owned", {})
        # Preserve cloud and error cooldowns through integration reloads/restarts.
        self.executor.cloud_last = saved.get("cloud_last", float("-inf"))
        self.executor.attempts = saved.get("attempts", {})
        self.executor.failures = saved.get("failures", {})
        self.entry.async_on_unload(async_track_time_interval(self.hass, self._tick, timedelta(seconds=30)))
        self.entry.async_on_unload(async_track_state_change_event(self.hass, list(self.entities.values()), self._tick))
        await self.day_budget.async_start()
        if hasattr(self.hass, "config"):
            await self.consumption.start()
            if self.hass.is_running:
                await self.annual_energy.start()
            else:
                async def annual_started(_event):
                    await self.annual_energy.start()
                self.entry.async_on_unload(self.hass.bus.async_listen_once("homeassistant_started", annual_started))
            @callback
            def import_consumption(_event=None):
                self.entry.async_create_background_task(self.hass, self.consumption.import_history(), "Strommanager consumption import")
            if self.hass.is_running:
                import_consumption()
                self.entry.async_create_background_task(self.hass, self.restore_car_soc(), "Strommanager last Tesla SoC")
            else:
                self.entry.async_on_unload(self.hass.bus.async_listen_once("homeassistant_started", import_consumption))
                self.entry.async_on_unload(self.hass.bus.async_listen_once("homeassistant_started", self.restore_car_soc))
        if self.hass.is_running:
            await self.async_update()
        else:
            self.entry.async_on_unload(self.hass.bus.async_listen_once("homeassistant_started", self._tick))
            self.entry.async_on_unload(self.hass.bus.async_listen_once("homeassistant_started", self.day_budget._tick))

    async def restore_car_soc(self, _event=None):
        """Recover display-only last known SoC; never feed it into decisions."""
        if self.last_car_soc is not None and self.last_car_seen is not None:
            return
        try:
            from homeassistant.components.recorder import get_instance, history
            now = dt_util.utcnow()
            entity_id = self.entities["car_soc"]
            def read_history():
                rows = history.get_significant_states(self.hass, now - timedelta(days=10), now,
                    [entity_id], include_start_time_state=True, significant_changes_only=False,
                    minimal_response=False, no_attributes=False)
                for state in reversed(rows.get(entity_id, [])):
                    try:
                        value = float(state.state)
                    except (ValueError, TypeError):
                        continue
                    if math.isfinite(value) and 0 <= value <= 100 and state.attributes.get("unit_of_measurement") == "%":
                        return value, state.last_updated.timestamp()
                return None
            value = await get_instance(self.hass).async_add_executor_job(read_history)
            if value is not None and (self.last_car_soc is None or self.last_car_seen is None):
                self.last_car_soc, self.last_car_seen = value
                await self.persist()
                self.publish()
        except Exception:
            # Recorder is optional; future live values will populate the cache.
            return

    @callback
    def _tick(self, _event):
        if not self._stopping and not self.lock.locked():
            self.entry.async_create_background_task(self.hass, self.async_update(), "SolarPilot decision")

    async def async_update(self):
        if self.lock.locked() or self._stopping:
            return
        if not self.grid_forecast.busy and (self.grid_forecast.attempted is None or dt_util.utcnow().timestamp()-self.grid_forecast.attempted >= 900) and hasattr(self.hass, "config"):
            self.entry.async_create_background_task(self.hass, self.grid_forecast.refresh(self.hass, dt_util.utcnow().timestamp()), "Strommanager Energy-Charts")
        if self.settings.planner_price_enabled and self.price_forecast.token and not self.price_forecast.busy and (self.price_forecast.attempted is None or dt_util.utcnow().timestamp()-self.price_forecast.attempted>=3600):
            self.entry.async_create_background_task(self.hass,self.price_forecast.refresh(self.hass,dt_util.utcnow().timestamp()),"Strommanager Energyforecast")
        async with self.lock:
            self.snapshot = self.read()
            # A historical Tesla failure is not an active fault while the wallbox is off.
            # Retain retry backoff and command history for subsequent diagnostics.
            if self.boolean('wallbox_enabled') is False and self.executor.error and self.executor.error.startswith(('car_current:', 'car_charge:')):
                self.executor.error = None
            if self.snapshot.car_soc is not None and 0 <= self.snapshot.car_soc <= 100:
                self.last_car_soc = self.snapshot.car_soc
                source = self.state("car_soc")
                reported = getattr(source, "last_reported", None) or getattr(source, "last_updated", None)
                self.last_car_seen = reported.timestamp() if reported else self.last_car_seen
            if self.snapshot.car_limit is not None and 0 <= self.snapshot.car_limit <= 100:
                self.last_car_limit = self.snapshot.car_limit
            await self.persist()
            if self.consumption.db and not self.consumption.sampling and self.snapshot.now-self.consumption.last_sample>=30:
                self.entry.async_create_background_task(self.hass, self.consumption.sample(self.snapshot.now), "Strommanager consumption learning")
            if self.mode not in ("observe", "paused"):
                self.charging_state = charging_state(self.snapshot, self.settings, self.charging_state)
            if self.mode == "charge_now":
                s=self.snapshot
                reached=(s.car_soc is not None and s.car_limit is not None and 0<=s.car_age<=self.settings.car_max_age_s and s.car_soc>=s.car_limit)
                if (self.immediate_stop_requested or reached) and s.charging is False:
                    self.mode=self.immediate_return_mode
                    self.immediate_stop_requested=False
                    await self.persist()
            decision_settings=self.settings
            if self.mode == "charge_now":
                current=self.state("car_current")
                maximum=current.attributes.get("max") if current else None
                try:
                    maximum=min(16,self.settings.max_amps,int(maximum))
                    if maximum<self.settings.ev_min_amps:maximum=0
                except (TypeError,ValueError):maximum=0
                if maximum:
                    decision_settings=replace(self.settings,max_amps=maximum)
            self.decision = (decide(self.snapshot, decision_settings, self.mode) if self.mode == "charge_now"
                             else decide_house(self.snapshot, self.settings, self.mode))
            if self.mode == "charge_now" and (self.immediate_stop_requested or not maximum):
                self.decision=replace(self.decision,target_amps=0,reason="Tesla-Sofortladen wird beendet" if self.immediate_stop_requested else "Tesla-Sofortladen wartet auf gültige Ladestromgrenzen")
            def attribute_number(state,key=None):
                try:
                    value = float(state.attributes[key] if key else state.state)
                    return value if math.isfinite(value) else None
                except (AttributeError,KeyError,TypeError,ValueError):
                    return None
            floor = self.battery_minimum_soc()
            actuator = self.state('discharge_limit')
            unit = actuator.attributes.get('unit_of_measurement') if actuator else None
            factor = 1000 if unit=='kW' else 1 if unit=='W' else None
            upper,step = attribute_number(actuator,'max'),attribute_number(actuator,'step')
            maximum = upper*factor if upper is not None and factor else None
            increment = step*factor if step is not None and factor else None
            house_updated = self.consumption.result.get('updated')
            forecast_inputs_valid = (isinstance(house_updated,(int,float)) and 0<=self.snapshot.now-house_updated<=900
                )
            inputs_valid = forecast_inputs_valid
            energy_plan = self.planner.status(self.snapshot.now)
            if self.mode == "charge_now" and not self.immediate_stop_requested:
                await self.prepare_vehicle()
            if self.mode == "charge_now":
                self.energy_control={'enabled':True,'source':'charge_now','reason':self.decision.reason,'discharge_w':0,'replan':False}
            else:
                self.decision,self.energy_control = apply_house_plan(self.snapshot,self.settings,self.decision,self.mode,
                    energy_plan,device_min_soc=floor,device_max_w=maximum,device_step_w=increment,inputs_valid=inputs_valid)
            pending = self.car_wake.get('pending')
            if self.mode == 'charge_now' and not self.immediate_stop_requested and pending is not None and not vehicle_confirmed(self,pending):
                self.decision=replace(self.decision,target_amps=0,may_control_car=False,
                    reason='Tesla geweckt · warte auf bestätigte aktuelle Fahrzeugdaten')
                self.energy_control['reason']=self.decision.reason
            if self.energy_control['replan'] and not self.planner.busy:
                self.planner.attempted = None
            self.adapter_error = None
            if self.mode == "paused" and self.pause_release_pending:
                current = self.current_settings()
                if current["discharge_limit"] == 2500:
                    self.pause_release_pending = False
                else:
                    await self.executor.run(
                        self.snapshot.now, [Command("discharge_limit", 2500)],
                        self.settings.cloud_interval_s, current,
                    )
                    self.pause_release_pending = self.number("discharge_limit") != 2500
                await self.persist()
            if self.mode not in ("observe", "paused"):
                try:
                    await self.executor.run(
                        self.snapshot.now, plan(self.snapshot, self.decision, self.settings),
                        self.settings.cloud_interval_s, self.current_settings(),
                    )
                except Exception as exc:
                    self.adapter_error = str(exc)[:300]
                await self.persist()
            if hasattr(self.hass, "config") and not self.planner.busy:
                self.entry.async_create_background_task(self.hass,self.planner.refresh(self),"Strommanager energy plan")
            self.updated = dt_util.utcnow().isoformat()
            self.publish()

    async def prepare_vehicle(self):
        """Wake only during explicitly requested immediate charging."""
        pending = self.car_wake.get('pending')
        if vehicle_confirmed(self,pending):
            if pending is not None:
                self.car_wake.pop('pending',None)
                self.car_wake.pop('reason',None)
            return
        if not self.snapshot.wallbox_enabled or self.snapshot.charging is True:
            return
        now=self.snapshot.now
        if self.age('wallbox_enabled',now)>self.settings.meter_max_age_s:
            self.car_wake['reason']='Tesla-Ladestart wartet auf aktuelle Wallbox-Rückmeldung'
            return
        # A current contrary report wins over a planning assumption; do not wake an absent/unplugged car.
        if ((self.age('car_home',now)<=self.settings.car_max_age_s and not self.snapshot.at_home)
                or (self.age('car_cable',now)<=self.settings.car_max_age_s and not self.snapshot.cable)):
            self.car_wake['reason']='Tesla nicht zuhause oder nicht angeschlossen'
            return
        attempts=[stamp for stamp in self.car_wake.get('attempts',[]) if 0<=now-stamp<86400]
        if attempts and now-attempts[-1]<900 or len(attempts)>=3:
            return
        from homeassistant.helpers import entity_registry as er
        registry=er.async_get(self.hass)
        soc=registry.async_get(self.entities['car_soc'])
        candidates=[e.entity_id for e in registry.entities.values() if soc and soc.device_id
            and e.device_id==soc.device_id and e.domain=='button' and not e.disabled_by
            and any(word in (str(e.unique_id)+' '+str(e.original_name)).lower() for word in ('wake','aufweck','wecken'))]
        if len(candidates)!=1:
            self.car_wake['reason']='Tesla-Ladestart wartet · eindeutige Aufwecken-Taste der Tesla-Integration fehlt'
            return
        self.car_wake={'attempts':attempts+[now],'pending':now,'reason':'Tesla aufwecken · aktuelle Fahrzeugdaten vor Ladestart prüfen'}
        await self.persist()
        try:
            await self.hass.services.async_call('button','press',{'entity_id':candidates[0]},blocking=True)
        except Exception as exc:
            self.car_wake['reason']='Tesla-Aufwecken fehlgeschlagen: '+str(exc)[:150]

    def current_settings(self):
        return {"discharge_limit": self.number("discharge_limit"), "car_current": self.number("car_current")}

    def _protection_confirmed(self):
        current = self.number("discharge_limit")
        return (self.decision is not None and current is not None
                and abs(current - self.decision.discharge_w) < 1)

    async def _send(self, command):
        key = command.channel
        state = self.state(key)
        if state is None:
            raise ServiceValidationError(f"{key}: Entität nicht verfügbar")
        entity = self.entities[key]
        if key in ("discharge_limit", "car_current"):
            if key == "car_current" and (not self._protection_confirmed() or self.boolean("grid_charge") is not False):
                raise ServiceValidationError("Warte auf Rückmeldung der freigegebenen Entladegrenze und Netzladung aus")
            unit = state.attributes.get("unit_of_measurement")
            expected = ("W", "kW") if key == "discharge_limit" else ("A",)
            if unit not in expected:
                raise ServiceValidationError(f"{key}: Einheit {unit!r} ist ungeeignet")
            value = float(command.value) / (1000 if unit == "kW" else 1)
            low, high = state.attributes.get("min"), state.attributes.get("max")
            step = state.attributes.get("step", 1)
            if low is None or high is None or not low <= value <= high:
                raise ServiceValidationError(f"{key}: Sollwert außerhalb der Gerätegrenzen")
            if step and abs((value - low) / step - round((value - low) / step)) > 1e-5:
                raise ServiceValidationError(f"{key}: Sollwert passt nicht zur Schrittweite")
            await self.hass.services.async_call("number", "set_value", {"entity_id": entity, "value": value}, blocking=True)
        else:
            if key == "car_charge" and command.value and (not self._protection_confirmed() or self.boolean("grid_charge") is not False):
                raise ServiceValidationError("Ladestart wartet auf bestätigten Speicherschutz")
            await self.hass.services.async_call("switch", "turn_on" if command.value else "turn_off", {"entity_id": entity}, blocking=True)

    async def persist(self):
        payload = {
            "mode": self.mode,
            "pause_release_pending": self.pause_release_pending,
            "immediate_return_mode": self.immediate_return_mode,
            "immediate_stop_requested": self.immediate_stop_requested,
            "last_car_soc": self.last_car_soc,
            "last_car_seen": self.last_car_seen,
            "last_car_limit": self.last_car_limit,
            "car_wake": self.car_wake,
            "charging_state": asdict(self.charging_state),
            "baselines": self.executor.baselines, "owned": self.executor.owned,
            "cloud_last": self.executor.cloud_last if math.isfinite(self.executor.cloud_last) else 0,
            "attempts": dict(self.executor.attempts), "failures": dict(self.executor.failures),
        }
        # Copy mutable ownership maps so comparisons detect subsequent changes.
        payload["baselines"] = dict(self.executor.baselines)
        payload["owned"] = dict(self.executor.owned)
        if payload != self._saved_payload:
            await self.store.async_save(payload)
            self._saved_payload = payload

    async def async_configure_price(self, token):
        if not isinstance(token,str) or len(token)>512 or any(ch.isspace() for ch in token):
            raise ServiceValidationError("Ungültiger API-Key")
        self.hass.config_entries.async_update_entry(self.entry,options={**self.entry.options,"energyforecast_token":token})

    async def async_configure(self, changes):
        try:
            settings = Settings(**{**asdict(self.settings), **changes})
        except (ValueError, TypeError) as exc:
            raise ServiceValidationError(f"Ungültige Einstellung: {exc}") from exc
        self.hass.config_entries.async_update_entry(self.entry, options={
            **self.entry.options, "settings": asdict(settings),
        })

    async def async_configure_sources(self, sources):
        allowed={"entities","learning","display","historical_temperature"}
        if set(sources)-allowed:
            raise ServiceValidationError("Unbekannte Quellengruppe")
        current_display=display_sources(self.entities,self.entry.options.get("display_sources"))
        try:
            for group,current,defaults in (("entities",self.entities,ENTITY_DEFAULTS),("learning",self.consumption.sources,LEARNING_DEFAULTS),("display",current_display,current_display)):
                values=sources.get(group,{})
                if not isinstance(values,dict):raise ValueError("Zuordnungen müssen Objekte sein")
                validate_mapping(self.hass,values,current,defaults)
            historical=sources.get("historical_temperature",self.consumption.history_temperature_entities())
            if not isinstance(historical,list) or not all(isinstance(v,str) and ENTITY_ID.fullmatch(v) and v.startswith("sensor.") for v in historical):
                raise ValueError("Temperaturhistorie: Sensor-Entity-IDs erforderlich")
        except ValueError as exc:
            raise ServiceValidationError(str(exc)) from exc
        entities={**self.entities,**sources.get("entities",{})}
        if len(set(entities.values()))!=len(entities):
            raise ServiceValidationError("Regelungsentitäten dürfen nicht doppelt zugeordnet werden")
        actuators=("discharge_limit","wallbox_enabled","car_limit","car_current","car_charge")
        if any(entities.get(k)!=self.entities.get(k) for k in actuators) and self.mode not in ("observe","paused"):
            raise ServiceValidationError("Vor Änderungen steuerbarer Geräte die Regelung pausieren")
        options={**self.entry.options,"entities":entities,
            "consumption_sources":{**self.consumption.sources,**sources.get("learning",{})},
            "display_sources":{**self.entry.options.get("display_sources",{}),**sources.get("display",{})},
            "historical_temperature":list(dict.fromkeys(historical))}
        changed_targets=[key for key in actuators if entities.get(key)!=self.entities.get(key)]
        for key in changed_targets:
            self.executor.baselines.pop(key,None)
            self.executor.owned.pop(key,None)
            self.executor.attempts.pop(key,None)
            self.executor.failures.pop(key,None)
        if changed_targets:
            await self.persist()
        if entities.get("car_soc")!=self.entities.get("car_soc"):
            self.last_car_soc=None
            self.last_car_seen=None
            await self.persist()
        if entities.get("car_limit")!=self.entities.get("car_limit"):
            self.last_car_limit=None
            await self.persist()
        if options!=self.entry.options:
            self.hass.config_entries.async_update_entry(self.entry,options=options)

    async def async_set_mode(self, mode):
        if mode == "charge_minimum":
            mode = "auto"
        if mode not in MODES:
            raise ServiceValidationError("Unbekannter Betriebsmodus")
        if mode not in ("observe", "paused") and self.mode in ("observe", "paused"):
            raise ServiceValidationError("Aktive Steuerung zuerst mit 'Aktivieren' freigeben")
        async with self.lock:
            self.pause_release_pending = mode == "paused"
            if self.mode == "charge_now" and mode != "charge_now":
                self.immediate_return_mode=mode
                self.immediate_stop_requested=True
            else:
                if mode == "charge_now" and self.mode != "charge_now":
                    self.immediate_return_mode=self.mode
                    self.immediate_stop_requested=False
                self.mode = mode
            await self.persist()
        await self.async_update()

    async def async_activate(self, mode="auto"):
        """Explicit activation; no automatic activation at setup."""
        if mode == "charge_minimum":
            mode = "auto"
        async with self.lock:
            if mode not in ("auto", "storage_first", "charge_minimum", "charge_now"):
                raise ServiceValidationError("Ungültiger Modus für Aktivierung")
            s = self.read()
            if (s.current_discharge_w is None or s.grid_charge_enabled is None
                    or (mode == "charge_now" and s.car_current is None)):
                raise ServiceValidationError("Steuerbare Entitäten oder Einheiten prüfen")
            actuator = self.state("discharge_limit")
            if actuator.attributes.get("min", 1) > 0:
                raise ServiceValidationError("Entladebegrenzung auf 0 W wird vom Gerät nicht unterstützt")
            if mode == "charge_now" and self.mode != "charge_now":
                self.immediate_return_mode=self.mode
                self.immediate_stop_requested=False
            self.mode = mode
            self.pause_release_pending = False
            await self.persist()
        await self.async_update()

    async def async_stop(self):
        # Unloading never changes devices.
        self._stopping = True
        self.planner.stopped = True
        self.consumption.stopped = True
        await self.annual_energy.stop()
        await self.day_budget.async_stop()
        async with self.lock:
            await self.persist()

    def subscribe(self, listener):
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)

    @callback
    def publish(self):
        for listener in tuple(self.listeners):
            listener()

    def solar_times(self):
        """HA astronomical events for each displayed local day; no weather API."""
        today = dt_util.utcnow().astimezone(ZoneInfo(getattr(getattr(self.hass, "config", None), "time_zone", "Europe/Berlin"))).date()
        cached = getattr(self, "_solar_times", None)
        if cached and cached[0] == today:
            return cached[1]
        try:
            from homeassistant.helpers.sun import get_astral_event_date
            days = {}
            for offset in (0, 1):
                date = today + timedelta(days=offset)
                rising = get_astral_event_date(self.hass, "sunrise", date)
                setting = get_astral_event_date(self.hass, "sunset", date)
                if rising and setting:
                    days[date.isoformat()] = {"rise": rising.timestamp(), "set": setting.timestamp()}
            self._solar_times = (today, days)
            return days
        except (ImportError, AttributeError, ValueError, KeyError):
            return {}

    def status(self):
        snapshot = asdict(self.snapshot) if self.snapshot else None
        if snapshot:
            snapshot = {k: (v if not isinstance(v, float) or math.isfinite(v) else None) for k, v in snapshot.items()}
        # The frontend state stream omits unchanged sensor reports. Publish real
        # HA report timestamps for display freshness, independently of last_updated.
        report_ids = set(self.entities.values()) | set(self.consumption.sources.values())
        source_reports = {}
        for entity_id in report_ids:
            state = self.hass.states.get(entity_id)
            stamp = getattr(state, "last_reported", None) if state else None
            if stamp:
                source_reports[entity_id] = stamp.timestamp()
        return {
            "annual_energy": self.annual_energy.status(),
            "solar_times": self.solar_times(),
            "energy_control": self.energy_control,
            "energy_plan": self.planner.status(dt_util.utcnow().timestamp()),
            "grid_forecast": self.grid_forecast.status(dt_util.utcnow().timestamp(), self.settings),
            "price_forecast": self.price_forecast.status(dt_util.utcnow().timestamp(), self.settings),
            "source_reports": source_reports,
            "last_car_soc": self.last_car_soc,
            "last_car_seen": self.last_car_seen,
            "last_car_limit": self.last_car_limit,
            "car_wake": self.car_wake,
            "entry_id": self.entry.entry_id, "mode": self.mode, "immediate_return_mode": self.immediate_return_mode,
            "updated": self.updated,
            "error": self.adapter_error or self.executor.error,
            "decision": asdict(self.decision) if self.decision else None,
            "snapshot": snapshot, "settings": asdict(self.settings),
            "entities": self.entities, "entity_labels": ENTITY_LABELS, "history": self.executor.history,
            "source_entities": {"display": display_sources(self.entities,self.entry.options.get("display_sources")),
                "display_labels": DISPLAY_LABELS, "learning_labels": LEARNING_LABELS, "learning": dict(self.consumption.sources),
                "historical_temperature": self.consumption.history_temperature_entities(),
                "outputs": dict(self.output_entities)},
            "charging_state": asdict(self.charging_state),
            "day_budget": self.day_budget.status(),
            "consumption_comparison": consumption_comparison(self.snapshot, self.settings, self.consumption.result) if self.snapshot else {},
            "consumption_forecast": {**self.consumption.result, "importing": self.consumption.importing, "error": self.consumption.error},
        }
