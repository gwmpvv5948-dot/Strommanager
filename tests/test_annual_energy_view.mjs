import test from 'node:test';
import assert from 'node:assert/strict';
import {annualEnergyCard,annualHistoryChart,annualRatios} from '../custom_components/solar_pilot/frontend/annual-energy-view.js';
test('annual balance labels all three terms and meter exchange',()=>{
 const html=annualEnergyCard({status:{settings:{annual_new_import_start_kwh:0,annual_new_export_start_kwh:0},annual_energy:{year:2026,kwh:1234.5,import_kwh:1000,generation_kwh:2500,export_kwh:2265.5,change:'2026-10-12',rows:[{label:'Dach',kwh:2000}],errors:[]}}});
 for(const text of ['Stromverbrauch nach Jahr','1.234,5','Netzbezug','Erzeugung gesamt','Einspeisung','2026-10-12','Anfangsstand'])assert.ok(html.includes(text),text);
 assert.ok(html.includes('<details'));assert.ok(!html.includes('undefined'));
});
test('missing sources never fabricated as zero annual consumption',()=>{
 const html=annualEnergyCard({status:{settings:{},annual_energy:{year:2027,kwh:null,errors:['Dach: Statistik fehlt'],rows:[]}}});
 assert.match(html,/Dach: Statistik fehlt/);assert.ok(!html.includes('NaN'));assert.ok(html.includes('—'));
});
test('history sits in same card and distinguishes partial/full/current years',()=>{
 const html=annualEnergyCard({status:{settings:{},annual_energy:{year:2026,kwh:4000,rows:[],history:[{year:2024,kwh:1500,complete:false,start:'2024-08-08T00:00:00+02:00'},{year:2025,kwh:4300,complete:true,start:'2025-01-01T00:00:00+01:00'}]}}});
 assert.equal((html.match(/<section/g)||[]).length,1);
 for(const label of ['Stromverbrauch nach Jahr','2024','2025','2026','ab 08.08.','ganzes Jahr','bis heute','Schraffiert = Teiljahr'])assert.ok(html.includes(label),label);
 assert.ok(html.includes('annual-table'));
});

test('three meter bars and ratios use actual history terms, never invent a split',()=>{
 const row={year:2025,kwh:4319,import_kwh:1480,generation_kwh:7420,export_kwh:4581,complete:true};
 const a={year:2026,kwh:4447.4,import_kwh:1316.5,generation_kwh:7911.3,export_kwh:4780.4,history:[row]};
 const chart=annualHistoryChart(a);assert.match(chart,/annual-consumption-line/);assert.match(chart,/7.420/);
 assert.ok(Math.abs(annualRatios(row).autarky-65.73)<.01);
 assert.ok(Math.abs(annualRatios(row).selfUse-38.26)<.01);
 assert.equal(annualRatios({kwh:1505}).autarky,null);
 assert.equal(annualRatios({kwh:0,import_kwh:0,generation_kwh:0,export_kwh:0}).selfUse,null);
 assert.equal(annualRatios({...row,export_kwh:9000}).autarky,null);
 const balance=annualHistoryChart(a,'balance');assert.ok(!balance.includes('annual-consumption-line'));assert.match(balance,/4.319/);
 const unknown=annualHistoryChart({year:2026,kwh:null,history:[{year:2024,kwh:1505}]});
 assert.ok(!/NaN|undefined/.test(unknown));assert.ok(!unknown.includes('Netzbezug: 0'));
});
