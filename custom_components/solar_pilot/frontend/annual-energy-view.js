import {esc,fmt} from './view-format.js?v=0.1.133';

export function annualHistoryChart(a){
  const rows=[...(a.history||[]),{year:a.year,kwh:a.kwh,current:true}];
  const max=Math.max(1,...rows.map(r=>Number.isFinite(r.kwh)?r.kwh:0));
  const label=r=>r.current?'bis heute':r.complete?'ganzes Jahr':r.kwh==null?'keine Daten':`ab ${`${r.start.slice(8,10)}.${r.start.slice(5,7)}.`}`;
  return `<div class="annual-history"><span class="sub">Jahresverlauf · kWh</span><div class="annual-history-bars" role="img" aria-label="${esc(rows.map(r=>`${r.year}: ${fmt(r.kwh,'kWh',1)}, ${label(r)}`).join('; '))}">${rows.map(r=>`<div class="annual-history-column ${r.current?'current':r.complete?'complete':'partial'}"><span class="annual-history-value">${fmt(r.kwh,'',0)}</span><div class="annual-history-track"><i style="height:${Number.isFinite(r.kwh)?Math.max(1,r.kwh/max*100):0}%"></i>${r.kwh==null?'<span>—</span>':''}</div><strong>${esc(r.year)}</strong><small>${esc(label(r))}</small></div>`).join('')}</div>${a.history_error?`<p class="note">${esc(a.history_error)}</p>`:''}${rows.some(r=>!r.current&&!r.complete)?'<p class="sub">Schraffiert = Teiljahr; fehlende Monate werden nicht hochgerechnet.</p>':''}</div>`;
}

export function annualEnergyCard(panel){
  const a=panel.status?.annual_energy;
  if(!a)return '';
  const zone=panel._hass?.config?.time_zone||'Europe/Berlin';
  const date=a.through?new Intl.DateTimeFormat('de-DE',{timeZone:zone,day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(a.through*1000):'';
  const format=value=>fmt(value,'kWh',1);
  return `<section class="card full annual-energy-card"><div class="card-title"><h2><ha-icon icon="mdi:home-lightning-bolt"></ha-icon> Stromverbrauch ${esc(a.year)}</h2><span class="sub">1. Januar bis heute</span></div>
    <div class="annual-energy-summary"><strong class="annual-energy-total">${format(a.kwh)}</strong><span class="sub">Haus + Tesla · Energiebilanz${date?` · Stand ${esc(date)}`:''}</span></div>
    <div class="annual-energy-equation"><div><span>Netzbezug</span><strong>${format(a.import_kwh)}</strong></div><b>+</b><div><span>Erzeugung gesamt</span><strong>${format(a.generation_kwh)}</strong></div><b>−</b><div><span>Einspeisung</span><strong>${format(a.export_kwh)}</strong></div></div>
    ${a.errors?.length?`<p class="note weather-warning">${a.errors.map(esc).join(' · ')}</p>`:''}
    <details class="annual-energy-details"><summary>Berechnung und Zählerwechsel</summary>
      <div class="annual-energy-rows">${(a.rows||[]).map(r=>`<div><span>${esc(r.label)}</span><strong>${format(r.kwh)}</strong></div>`).join('')}</div>
      <p class="note">Verbrauch = Netzbezug + Erzeugung von Dach, Garage und Schuppen − Einspeisung. Die Jahresdifferenzen stammen aus den HA-Langzeitstatistiken; aktuelle Zählerstände ergänzen den noch nicht verbuchten Rest. Alte und neue Netz-Zähler werden getrennt bilanziert.</p>
      <p class="note">Zählerwechsel: ${esc(a.change||'—')} · Anfangsstand neuer Bezugszähler ${format(panel.status.settings?.annual_new_import_start_kwh)} · neuer Einspeisezähler ${format(panel.status.settings?.annual_new_export_start_kwh)}. Voreinstellung jeweils 0 kWh; unter Einstellungen → Jahresbilanz anpassbar. Fehlende Jahresanfangsstände werden nicht als 0 angenommen.</p>
      <p class="note">Bilanz nach den angegebenen Energiezählern, einschließlich Tesla und Verlusten. Eine Änderung des Hausspeicher-Ladestands zwischen Jahresanfang und heute wird nicht herausgerechnet.</p>
    </details>${annualHistoryChart(a)}</section>`;
}
