import {esc,fmt} from './view-format.js?v=0.1.133';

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
    </details></section>`;
}
