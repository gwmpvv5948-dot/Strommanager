"""Background-only recorder adapter for the annual balance; no device control."""
import asyncio
from datetime import datetime, timedelta
from functools import partial
import logging
from zoneinfo import ZoneInfo

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .annual_energy import ANNUAL_SOURCES, annual_anchors, annual_balance, meter_kwh, historical_balances
from .source_config import display_sources

_LOGGER = logging.getLogger(__name__)


class AnnualEnergyTracker:
    def __init__(self, controller):
        self.controller = controller
        self.anchors = {}
        self.error = None
        self.stopped = False
        self.task = None
        self.cache_key = None
        self.archive = []
        self.archive_day = None
        self.archive_error = None

    async def start(self):
        hass, entry = self.controller.hass, self.controller.entry
        entry.async_on_unload(async_track_time_interval(hass, self.refresh, timedelta(hours=1)))
        self.task = entry.async_create_background_task(hass, self.refresh(), 'Strommanager annual energy')

    async def stop(self):
        self.stopped = True
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass

    async def refresh(self, _event=None):
        if self.stopped:
            return
        c = self.controller
        now = dt_util.utcnow().astimezone(ZoneInfo(c.hass.config.time_zone))
        mapping = display_sources(c.entities, c.entry.options.get('display_sources'))
        sources = {key: mapping[key] for key in ANNUAL_SOURCES}
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period
            start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            values = await get_instance(c.hass).async_add_executor_job(partial(
                statistics_during_period, c.hass, start-timedelta(hours=2), now,
                list(set(sources.values())), 'hour', units={'energy': 'kWh'}, types={'sum', 'state'},
            ))
            anchors = annual_anchors(values, sources, now, c.settings)
            archive = None
            if self.archive_day != now.date():
                try:
                    history = await get_instance(c.hass).async_add_executor_job(partial(
                        statistics_during_period, c.hass, start.replace(year=2000), start,
                        list(set(sources.values())), 'day', units={'energy': 'kWh'}, types={'sum', 'state'},
                    ))
                    archive = historical_balances(history, sources, now, c.settings)
                    self.archive_error = None
                except Exception as exc:
                    _LOGGER.warning('Strommanager Jahresverlauf konnte nicht geladen werden: %s', exc)
                    self.archive_error = 'Vergangene Jahre konnten nicht geladen werden'

        except Exception as exc:
            _LOGGER.warning('Strommanager Jahresbilanz konnte nicht geladen werden: %s', exc)
            self.error = 'Jahresstatistiken konnten nicht geladen werden'
        else:
            if not self.stopped:
                self.anchors, self.error = anchors, None
                self.cache_key = now.year
                if archive is not None:
                    self.archive = archive
                    self.archive_day = now.date()
        if not self.stopped:
            c.publish()

    @callback
    def status(self):
        now = dt_util.utcnow()
        zone = getattr(getattr(self.controller.hass, 'config', None), 'time_zone', 'Europe/Berlin')
        year = now.astimezone(ZoneInfo(zone)).year
        if year != self.cache_key:
            return {'year': year, 'kwh': None, 'rows': [], 'errors': [self.error or 'Jahresstatistiken werden geladen']}
        live = {}
        for row in self.anchors.get('rows', []):
            if not row.get('tracks_live'):
                continue
            state = self.controller.hass.states.get(row['entity_id'])
            value = meter_kwh(state)
            stamp = getattr(state, 'last_reported', None) if state else None
            if value is not None and stamp and 0 <= (now-stamp).total_seconds() <= 7200:
                live[row['entity_id']] = (value, stamp.timestamp())
        result = annual_balance(self.anchors, live)
        result['history'] = self.archive
        result['history_error'] = self.archive_error
        if self.error:
            result['errors'].append(self.error)
        return result
