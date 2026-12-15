import {esc,fmt} from './view-format.js?v=0.1.133';

const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0;
const amount=(v,d=0)=>valid(v)?v.toLocaleString('de-DE',{minimumFractionDigits:d,maximumFractionDigits:d}):'—';
const terms=[['import_kwh','Netzbezug','#3d96d5'],['generation_kwh','Erzeugung gesamt','#ce9b10'],['export_kwh','Einspeisung','#9580e8']];
const label=r=>r.current?'bis heute':r.complete?'ganzes Jahr':r.kwh==null?'keine Daten':/^\d{4}-\d{2}-\d{2}/.test(r.start||'')?`ab ${r.start.slice(8,10)}.${r.start.slice(5,7)}.`:'Teiljahr';
export const annualRows=a=>[...(a.history||[]),{...a,current:true}];
export function annualRatios(r){
  const i=r.import_kwh,g=r.generation_kwh,e=r.export_kwh,c=r.kwh;
  const consistent=[i,g,e,c].every(valid)&&e<=g+.001&&i<=c+.001;
  return {autarky:consistent&&c>0?(c-i)/c*100:null,selfUse:consistent&&g>0?(g-e)/g*100:null};
}

export function annualHistoryChart(a,mode='values'){
  const rows=annualRows(a),balance=mode==='balance';
  const peak=Math.max(1,...rows.flatMap(r=>(balance?[r.kwh]:[r.kwh,...terms.map(([key])=>r[key])]).filter(valid)));
  const rough=peak/4,power=10**Math.floor(Math.log10(rough)),step=[1,2,2.5,5,10].find(n=>n*power>=rough)*power;
  const max=Math.ceil(peak/step)*step,w=Math.max(960,rows.length*320),left=65,right=20,top=35,bottom=305,group=(w-left-right)/Math.max(1,rows.length),y=v=>bottom-v/max*(bottom-top);
  const grid=Array.from({length:Math.round(max/step)+1},(_,i)=>i*step).map(v=>`<line x1="${left}" x2="${w-right}" y1="${y(v)}" y2="${y(v)}" class="annual-grid"/><text x="${left-12}" y="${y(v)+5}" text-anchor="end" class="annual-axis">${amount(v)}</text>`).join('');
  const bars=rows.map((r,index)=>{
    const x=left+index*group,barW=Math.min(48,group*.16),gap=5,start=x+group*.18,partial=!r.current&&!r.complete;
    const keys=balance?[['kwh','Verbrauch','#59b99b']]:terms;
    return `<g><title>${esc(r.year)} · ${esc(label(r))}</title>${keys.map(([key,name,color],j)=>{
      const v=r[key],bx=balance?x+group*.38:start+j*(barW+gap);
      return valid(v)?`<g><title>${esc(name)}: ${amount(v,1)} kWh</title><rect x="${bx}" y="${y(v)}" width="${barW}" height="${bottom-y(v)}" rx="4" fill="${color}"/>${partial?`<rect x="${bx}" y="${y(v)}" width="${barW}" height="${bottom-y(v)}" fill="url(#annual-partial)"/>`:''}<text x="${bx+barW/2}" y="${y(v)-9}" text-anchor="middle" class="annual-bar-label">${amount(v)}</text></g>`:`<text x="${bx+barW/2}" y="${bottom-8}" text-anchor="middle" class="annual-axis">—</text>`;
    }).join('')}${!balance&&valid(r.kwh)?`<path d="M ${x+group*.1} ${y(r.kwh)} H ${x+group*.72}" class="annual-consumption-line"/><circle cx="${x+group*.72}" cy="${y(r.kwh)}" r="4" fill="currentColor"/><text x="${x+group*.75}" y="${y(r.kwh)-3}" class="annual-consumption-label">${amount(r.kwh)}</text><text x="${x+group*.75}" y="${y(r.kwh)+15}" class="annual-axis">Verbrauch</text>`:''}<text x="${x+group*.5}" y="${bottom+26}" text-anchor="middle" class="annual-year">${esc(r.year)}</text><text x="${x+group*.5}" y="${bottom+47}" text-anchor="middle" class="annual-axis">${esc(label(r))}</text></g>`;
  }).join('');
  return `<div class="annual-chart-scroll"><svg class="annual-chart" viewBox="0 0 ${w} 365" role="img" aria-label="${esc(rows.map(r=>`${r.year} ${label(r)}: Netzbezug ${amount(r.import_kwh,1)}, Erzeugung ${amount(r.generation_kwh,1)}, Einspeisung ${amount(r.export_kwh,1)}, Verbrauch ${amount(r.kwh,1)} kWh`).join('; '))}"><defs><pattern id="annual-partial" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(40)"><rect width="4" height="9" fill="var(--card-background-color,#20362c)" opacity=".8"/></pattern></defs>${grid}${bars}</svg></div>`;
}

export function annualEnergyCard(panel){
  const a=panel.status?.annual_energy;if(!a)return '';
  const rows=annualRows(a),mode=panel.annualView==='balance'?'balance':'values';
  const zone=panel._hass?.config?.time_zone||'Europe/Berlin';
  const date=a.through?new Intl.DateTimeFormat('de-DE',{timeZone:zone,day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(a.through*1000):'';
  const format=value=>fmt(valid(value)?value:null,'kWh',1);
  return `<section class="card full annual-energy-card"><div class="card-title"><h2><ha-icon icon="mdi:home-lightning-bolt"></ha-icon> Stromverbrauch nach Jahr</h2><div class="annual-view-switch" role="group" aria-label="Jahresvergleich Darstellung"><button data-annual-view="values" aria-pressed="${mode==='values'}">3 Werte</button><button data-annual-view="balance" aria-pressed="${mode==='balance'}">Bilanz</button></div></div>
    <p class="sub">${mode==='values'?'Je Jahr die drei Zählerwerte nebeneinander, gestrichelt der daraus berechnete Verbrauch':'Berechneter Verbrauch je Jahr'} · kWh</p>
    <div class="annual-legend">${mode==='values'?terms.map(([,name,color])=>`<span><i style="background:${color}"></i>${name}</span>`).join(''):''}<span><i class="${mode==='values'?'annual-line-key':'annual-balance-key'}"></i>Verbrauch (Haus + Tesla)</span></div>
    ${annualHistoryChart(a,mode)}
    <div class="annual-table-scroll"><table class="annual-table"><thead><tr><th>Jahr</th><th>Netzbezug</th><th>Erzeugung</th><th>Einspeisung</th><th>Verbrauch</th><th>Autarkie</th><th>Eigenverbrauch</th></tr></thead><tbody>${rows.map(r=>{const ratios=annualRatios(r);return `<tr><th>${esc(r.year)} <span>${esc(label(r))}</span></th>${terms.map(([key])=>`<td class="annual-${key}">${amount(r[key],1)}</td>`).join('')}<td><strong>${amount(r.kwh,1)}</strong></td><td>${fmt(ratios.autarky,'%',0)}</td><td>${fmt(ratios.selfUse,'%',0)}</td></tr>`;}).join('')}</tbody></table></div>
    <p class="note">Schraffiert = Teiljahr; fehlende Monate werden nicht hochgerechnet. Verbrauch = Netzbezug + Erzeugung − Einspeisung.${date?` Stand ${esc(date)}.`:''}</p>
    ${a.errors?.length?`<p class="note weather-warning">${a.errors.map(esc).join(' · ')}</p>`:''}${a.history_error?`<p class="note weather-warning">${esc(a.history_error)}</p>`:''}
    <details class="annual-energy-details"><summary>Berechnung und Zählerwechsel</summary>
      <div class="annual-energy-rows">${(a.rows||[]).map(r=>`<div><span>${esc(r.label)}</span><strong>${format(r.kwh)}</strong></div>`).join('')}</div>
      <p class="note">Verbrauch = Netzbezug + Erzeugung von Dach, Garage und Schuppen − Einspeisung. Die Jahresdifferenzen stammen aus den HA-Langzeitstatistiken; aktuelle Zählerstände ergänzen den noch nicht verbuchten Rest. Alte und neue Netz-Zähler werden getrennt bilanziert.</p>
      <p class="note">Zählerwechsel: ${esc(a.change||'—')} · Anfangsstand neuer Bezugszähler ${format(panel.status.settings?.annual_new_import_start_kwh)} · neuer Einspeisezähler ${format(panel.status.settings?.annual_new_export_start_kwh)}. Voreinstellung jeweils 0 kWh; unter Einstellungen → Jahresbilanz anpassbar. Fehlende Jahresanfangsstände werden nicht als 0 angenommen.</p>
      <p class="note">Autarkie = (Verbrauch − Netzbezug) / Verbrauch. Eigenverbrauch = (Erzeugung − Einspeisung) / Erzeugung. Unvollständige oder widersprüchliche Werte bleiben als — sichtbar. Bilanz nach Energiezählern einschließlich Tesla und Verlusten; Unterschiede des Speicher-Ladestands werden nicht herausgerechnet.</p>
    </details></section>`;
}
