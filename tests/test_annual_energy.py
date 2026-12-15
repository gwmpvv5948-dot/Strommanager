"""Calendar boundaries, meter exchanges and reset-corrected annual balances."""
import importlib.util
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as N
import unittest
from zoneinfo import ZoneInfo

path=Path(__file__).parents[1]/'custom_components/solar_pilot/annual_energy.py'
spec=importlib.util.spec_from_file_location('annual_energy_test',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
TZ=ZoneInfo('Europe/Berlin')
S=N(annual_change_year=2026,annual_change_month=10,annual_change_day=12,
    annual_new_import_start_kwh=0,annual_new_export_start_kwh=0)

def moment(text): return datetime.fromisoformat(text).replace(tzinfo=TZ)
def row(end,state,total):
    return {'start':(end-timedelta(hours=1)).timestamp(),'end':end.timestamp(),'state':state,'sum':total}
def fixture(year=2026):
    now=datetime(year,11,29,20,tzinfo=TZ)
    jan=now.replace(month=1,day=1,hour=0)
    change=now.replace(year=2026,month=10,day=13,hour=0)
    data={id:[row(jan,1000,100),row(now,1100,200)] for id in m.ANNUAL_SOURCES.values()}
    # 300 old + 50 new import, 600 old + 30 new export, 100 per PV source.
    if year==2026:
        for key,amount in [('year_import_old',300),('year_export_old',600)]:
            data[m.ANNUAL_SOURCES[key]]=[row(jan,1000,100),row(change,1000+amount,100+amount),row(now,99999,99999)]
        for key,first,last in [('year_import_new',15,50),('year_export_new',24,30)]:
            data[m.ANNUAL_SOURCES[key]]=[row(change+timedelta(days=4),first,.1),row(now,last,last-first+.1)]
    return now,data

class AnnualEnergyTests(unittest.TestCase):
    def test_exchange_counts_initial_unrecorded_days_and_freezes_old_meter(self):
        now,data=fixture()
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,S))
        self.assertEqual(result['import_kwh'],350)
        self.assertEqual(result['generation_kwh'],300)
        self.assertEqual(result['export_kwh'],630)
        self.assertEqual(result['kwh'],20)
        self.assertFalse(result['errors'])

    def test_live_tail_counted_once_not_against_lifetime_total(self):
        now,data=fixture()
        anchors=m.annual_anchors(data,m.ANNUAL_SOURCES,now,S)
        live={m.ANNUAL_SOURCES['year_import_new']:(52,now.timestamp()+60),
              m.ANNUAL_SOURCES['year_import_old']:(99999,now.timestamp()+60)}
        self.assertEqual(m.annual_balance(anchors,live)['kwh'],22)
        self.assertEqual(m.annual_balance(anchors,live)['kwh'],22)

    def test_following_year_only_new_counters_and_jan_baseline(self):
        now,data=fixture(2027)
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,S))
        self.assertEqual(result['import_kwh'],100)
        self.assertEqual(result['export_kwh'],100)
        self.assertEqual(result['kwh'],300)
        self.assertTrue(all(r['kwh']==0 for r in result['rows'] if r['key'].endswith('_old')))

    def test_before_exchange_only_old_and_no_new_meter_statistics_needed(self):
        now,data=fixture(2025)
        for key in ('year_import_new','year_export_new'):data.pop(m.ANNUAL_SOURCES[key])
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,S))
        self.assertEqual(result['kwh'],300)
        self.assertFalse(result['errors'])

    def test_missing_january_reading_is_unknown_not_lifetime_consumption(self):
        now,data=fixture();data[m.ANNUAL_SOURCES['year_roof']].pop(0)
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,S))
        self.assertIsNone(result['kwh']);self.assertIsNone(result['generation_kwh'])
        self.assertIn('1. Januar',result['errors'][0])

    def test_reset_corrected_sum_used_even_when_lifetime_counter_resets(self):
        now,data=fixture();data[m.ANNUAL_SOURCES['year_roof']][-1]['state']=25
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,S))
        self.assertEqual(result['kwh'],20)

    def test_nonzero_installation_readings_are_subtracted(self):
        now,data=fixture();settings=N(**{**vars(S),'annual_new_import_start_kwh':5,'annual_new_export_start_kwh':2})
        result=m.annual_balance(m.annual_anchors(data,m.ANNUAL_SOURCES,now,settings))
        self.assertEqual(result['kwh'],17)

    def test_backwards_live_counter_waits_for_statistics_reconciliation(self):
        now,data=fixture();anchors=m.annual_anchors(data,m.ANNUAL_SOURCES,now,S)
        result=m.annual_balance(anchors,{m.ANNUAL_SOURCES['year_import_new']:(2,now.timestamp()+60)})
        self.assertIsNone(result['kwh']);self.assertIn('rückläufig',result['errors'][0])

    def test_energy_units_and_unavailable_states(self):
        def state(value,unit,**attrs):return N(state=value,attributes={'unit_of_measurement':unit,**attrs})
        self.assertEqual(m.meter_kwh(state('1500','Wh')),1.5)
        self.assertEqual(m.meter_kwh(state('1.5','MWh')),1500)
        self.assertIsNone(m.meter_kwh(state('nan','kWh')))
        self.assertIsNone(m.meter_kwh(state('unknown','kWh')))
        self.assertIsNone(m.meter_kwh(state('5','kW')))
        self.assertIsNone(m.meter_kwh(state('5','kWh',restored=True)))

    def test_timezone_year_boundary_not_utc_year(self):
        now,data=fixture();anchors=m.annual_anchors(data,m.ANNUAL_SOURCES,now,S)
        self.assertEqual(datetime.fromisoformat(anchors['start']).timestamp(),datetime(2025,12,31,23,tzinfo=ZoneInfo('UTC')).timestamp())

class HistoricalBalancesTests(unittest.TestCase):
    def history(self):
        def day(end,state,total):
            return {'start':(end-timedelta(days=1)).timestamp(),'end':end.timestamp(),'state':state,'sum':total}
        a=datetime(2024,8,8,tzinfo=TZ);b=datetime(2025,1,1,tzinfo=TZ);c=datetime(2026,1,1,tzinfo=TZ)
        data={}
        for key,id in m.ANNUAL_SOURCES.items():
            if key.endswith('_new'):continue
            first,second=(500,1000) if 'import' in key else (200,500) if 'export' in key else (1000,2000)
            data[id]=[day(a,100,0),day(b,100+first,first),day(c,100+first+second,first+second)]
        return data

    def test_full_2025_and_honest_partial_2024_no_current_year(self):
        result=m.historical_balances(self.history(),m.ANNUAL_SOURCES,datetime(2026,11,30,tzinfo=TZ),S)
        self.assertEqual([r['year'] for r in result],[2024,2025])
        self.assertFalse(result[0]['complete']);self.assertEqual(result[0]['kwh'],3300)
        self.assertTrue(result[0]['start'].startswith('2024-08-08'))
        self.assertEqual(result[0]['import_kwh'],500)
        self.assertEqual(result[0]['generation_kwh'],3000)
        self.assertEqual(result[0]['export_kwh'],200)
        self.assertTrue(result[1]['complete']);self.assertEqual(result[1]['kwh'],6500)

    def test_missing_source_stays_unknown(self):
        data=self.history();data.pop(m.ANNUAL_SOURCES['year_shed'])
        result=m.historical_balances(data,m.ANNUAL_SOURCES,datetime(2026,11,30,tzinfo=TZ),S)
        self.assertTrue(all(r['kwh'] is None for r in result))

    def test_no_history_no_fabricated_years(self):
        self.assertEqual(m.historical_balances({},m.ANNUAL_SOURCES,datetime(2026,11,30,tzinfo=TZ),S),[])
