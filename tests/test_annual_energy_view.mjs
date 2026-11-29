import test from 'node:test';
import assert from 'node:assert/strict';
import {annualEnergyCard} from '../custom_components/solar_pilot/frontend/annual-energy-view.js';
test('annual balance labels all three terms and meter exchange',()=>{
 const html=annualEnergyCard({status:{settings:{annual_new_import_start_kwh:0,annual_new_export_start_kwh:0},annual_energy:{year:2026,kwh:1234.5,import_kwh:1000,generation_kwh:2500,export_kwh:2265.5,change:'2026-10-12',rows:[{label:'Dach',kwh:2000}],errors:[]}}});
 for(const text of ['Stromverbrauch 2026','1.234,5 kWh','Netzbezug','Erzeugung gesamt','Einspeisung','2026-10-12','Anfangsstand'])assert.ok(html.includes(text),text);
 assert.ok(html.includes('<details'));assert.ok(!html.includes('undefined'));
});
test('missing sources never fabricated as zero annual consumption',()=>{
 const html=annualEnergyCard({status:{settings:{},annual_energy:{year:2027,kwh:null,errors:['Dach: Statistik fehlt'],rows:[]}}});
 assert.match(html,/Dach: Statistik fehlt/);assert.match(html,/annual-energy-total">—/);
});
