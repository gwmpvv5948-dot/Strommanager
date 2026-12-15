"""Read-only calendar-year electricity balance, including a grid meter exchange."""
from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite

ANNUAL_SOURCES = {
    'year_import_old': 'sensor.electricity_boxdorfer_str_35_gesamtverbrauch',
    'year_import_new': 'sensor.electricity_boxdorfer_str_35_gesamtbezug',
    'year_export_old': 'sensor.electricity_boxdorfer_str_35_gesamtproduktion',
    'year_export_new': 'sensor.electricity_boxdorfer_str_35_gesamteinspeisung',
    'year_roof': 'sensor.inverter_gesamtenergieertrag',
    'year_garage': 'sensor.garage_pv_sonoff_energy_total',
    'year_shed': 'sensor.schuppen_pv_sonoff_energy_total',
}
ANNUAL_LABELS = {
    'year_import_old': 'Jahresbilanz · Bezug alter Zähler',
    'year_import_new': 'Jahresbilanz · Bezug neuer Zähler',
    'year_export_old': 'Jahresbilanz · Einspeisung alter Zähler',
    'year_export_new': 'Jahresbilanz · Einspeisung neuer Zähler',
    'year_roof': 'Jahresbilanz · Dach Gesamtenergie',
    'year_garage': 'Jahresbilanz · Garage Gesamtenergie',
    'year_shed': 'Jahresbilanz · Schuppen Gesamtenergie',
}
LABELS = ('Bezug · alter Zähler', 'Bezug · neuer Zähler', 'Einspeisung · alter Zähler',
          'Einspeisung · neuer Zähler', 'Dach', 'Garage', 'Schuppen')


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if isfinite(value) else None
    except (ValueError, TypeError):
        return None


def timestamp(value):
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
        except ValueError:
            return None
    value = number(value)
    return value / 1000 if value is not None and value > 1e11 else value


def meter_kwh(state):
    if state is None or state.attributes.get('restored'):
        return None
    value = number(state.state)
    unit = state.attributes.get('unit_of_measurement')
    if value is None or value < 0 or unit not in ('Wh', 'kWh', 'MWh'):
        return None
    return value * {'Wh': .001, 'kWh': 1, 'MWh': 1000}[unit]


def annual_anchors(statistics, sources, now, settings, year=None, period_start=None):
    """Use HA's reset-corrected sums; never mistake a lifetime state for a year."""
    start = period_start or now.replace(year=year or now.year, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    change = start.replace(year=settings.annual_change_year, month=settings.annual_change_month,
                           day=settings.annual_change_day, hour=0, minute=0, second=0, microsecond=0)
    # The old meter's last day includes the exchange day. The new meter starts
    # at its own physical start reading, not at the first later HA observation.
    old_end = change + timedelta(days=1)
    rows = []
    for key, label in zip(ANNUAL_SOURCES, LABELS):
        old, new = key.endswith('_old'), key.endswith('_new')
        initial = None
        segment_start, segment_end = start, now
        if old:
            segment_end = min(now, old_end)
        if new:
            segment_start = max(start, change)
            if start <= change <= now:
                initial = settings.annual_new_import_start_kwh if 'import' in key else settings.annual_new_export_start_kwh
        active = segment_start < segment_end
        row = dict(key=key, label=label, entity_id=sources[key], kwh=0 if not active else None,
                   active=active, tracks_live=active and not (old and now >= old_end),
                   initial_kwh=initial, start=segment_start.isoformat(), end=segment_end.isoformat())
        rows.append(row)
        if not active:
            continue
        values = []
        for value in statistics.get(sources[key], []):
            stamp = timestamp(value.get('start'))
            end = timestamp(value.get('end'))
            total = number(value.get('sum'))
            if stamp is not None and total is not None:
                values.append(dict(start=stamp, end=end if end is not None else stamp+3600,
                                   total=total, state=number(value.get('state'))))
        values.sort(key=lambda v: v['end'])
        stop = segment_end.timestamp()
        last = next((v for v in reversed(values) if v['end'] <= stop), None)
        if last is None or stop-last['end'] > 7200:
            row['error'] = 'Statistik am Ende des Zeitraums fehlt'
            continue
        if initial is not None:
            first = next((v for v in values if v['start'] >= segment_start.timestamp()), None)
            if first is None or first['state'] is None:
                row['error'] = 'Erster Statistik-Zählerstand nach dem Wechsel fehlt'
                continue
            delta = last['total'] - first['total'] + first['state'] - initial
            row['baseline_kwh'] = initial
        else:
            first = next((v for v in reversed(values) if v['end'] <= segment_start.timestamp()), None)
            if first is None or segment_start.timestamp()-first['end'] > 3600:
                row['error'] = 'Statistik zum 1. Januar fehlt'
                continue
            delta = last['total'] - first['total']
            row['baseline_kwh'] = first['state']
        if delta < -.001:
            row['error'] = 'Widersprüchliche Zählerdifferenz'
            continue
        row.update(kwh=max(0, delta), anchor_state=last['state'], through=last['end'])
    return dict(year=year or now.year, start=start.isoformat(), change=change.date().isoformat(), rows=rows)


def annual_balance(anchors, live=None):
    """Add the not-yet-recorded tail once; keep missing components unknown."""
    live = live or {}
    rows = []
    for original in anchors.get('rows', []):
        row = dict(original)
        point = live.get(row['entity_id'])
        if row.get('tracks_live') and row['kwh'] is not None and point is not None:
            value, stamp = point
            if value is not None and row.get('anchor_state') is not None and stamp >= row['through']:
                delta = value - row['anchor_state']
                if delta < -.001:
                    row['kwh'] = None
                    row['error'] = 'Zählerstand rückläufig; Statistikabgleich ausstehend'
                else:
                    row['kwh'] += max(0, delta)
                    row['through'] = stamp
        rows.append(row)
    def total(keys):
        parts = [row['kwh'] for row in rows if row['key'] in keys]
        return sum(parts) if len(parts) == len(keys) and all(v is not None for v in parts) else None
    imported = total(('year_import_old', 'year_import_new'))
    exported = total(('year_export_old', 'year_export_new'))
    generated = total(('year_roof', 'year_garage', 'year_shed'))
    value = imported + generated - exported if all(v is not None for v in (imported, generated, exported)) else None
    errors = [f"{row['label']}: {row['error']}" for row in rows if row.get('error')]
    if value is not None and value < -.001:
        value = None
        errors.append('Einspeisung größer als Bezug und Erzeugung; Quellen prüfen')
    through = [row['through'] for row in rows if row.get('tracks_live') and row.get('through')]
    return {**anchors, 'rows': rows, 'kwh': round(max(0, value), 3) if value is not None else None,
            'import_kwh': imported, 'export_kwh': exported, 'generation_kwh': generated,
            'through': min(through) if through else None, 'errors': errors}


def historical_balances(statistics, sources, now, settings):
    """Reconstruct full years; incomplete first years use a common daily baseline."""
    dates = [timestamp(row.get('start')) for values in statistics.values() for row in values]
    dates = [datetime.fromtimestamp(t, now.tzinfo) for t in dates if t is not None]
    if not dates:
        return []
    results = []
    for year in range(min(d.year for d in dates), now.year):
        end = datetime(year+1, 1, 1, tzinfo=now.tzinfo)
        anchors = annual_anchors(statistics, sources, end, settings, year=year)
        result = annual_balance(anchors)
        complete = result['kwh'] is not None
        if not complete:
            # Do not invent January readings or extrapolate the rest of a year.
            # Skip the first partially recorded day for every needed source.
            starts = []
            for row in anchors['rows']:
                if not row['active'] or row['initial_kwh'] is not None:
                    continue
                candidates = [timestamp(v.get('end')) for v in statistics.get(row['entity_id'], [])
                              if number(v.get('sum')) is not None
                              and timestamp(v.get('end')) is not None
                              and datetime(year,1,1,tzinfo=now.tzinfo).timestamp() <= timestamp(v.get('end')) < end.timestamp()]
                if not candidates:
                    starts = []
                    break
                starts.append(min(candidates))
            if starts:
                common = datetime.fromtimestamp(max(starts), now.tzinfo)
                partial = annual_balance(annual_anchors(statistics, sources, end, settings, year=year, period_start=common))
                if partial['kwh'] is not None:
                    result = partial
        results.append({'year': year, 'kwh': result['kwh'], 'complete': complete,
                        'start': result['start'], 'end': end.isoformat(), 'errors': result['errors'],
                        'import_kwh': result['import_kwh'], 'generation_kwh': result['generation_kwh'],
                        'export_kwh': result['export_kwh']})
    return results
