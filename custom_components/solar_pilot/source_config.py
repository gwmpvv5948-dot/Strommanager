"""Entity mappings shared by settings, chart display and consumption learning."""
import re
from .const import ENTITY_DEFAULTS
from .annual_energy import ANNUAL_SOURCES, ANNUAL_LABELS

LEARNING_DEFAULTS = {
    "inverter": "sensor.inverter_wirkleistung",
    "garage": "sensor.garage_pv_sonoff_energy_power",
    "shed": "sensor.schuppen_pv_sonoff_energy_power",
    "temperature": "sensor.dresden_temperatur",
    "weather": "weather.dresden_stadt",
}
DISPLAY_LABELS = {
    **ANNUAL_LABELS,
    "grid_export_daily":"Energie jetzt · Einspeisung heute",
    "car_range":"Tesla · gemeldete Reichweite", "car_session_energy":"Tesla · hinzugefügte Ladeenergie dieser Sitzung",
    "garage_daily":"Energie jetzt · Garage Tagesertrag", "shed_daily":"Energie jetzt · Schuppen Tagesertrag", "grid_import_daily":"Energie jetzt · Netzbezug heute",
    "pv_daily": "WR-Tagesertrag · Monatsreferenz", "roof_daily": "Dach-Tagesertrag",
    "benefit_garage_energy": "PV-Vorteil · Garage Energiezähler",
    "benefit_shed_energy": "PV-Vorteil · Schuppen Energiezähler",
    "benefit_export_energy": "PV-Vorteil · Einspeisezähler",
    "total_consumption": "Tagesverbrauch · Haus + Tesla", "battery_min_soc": "Hausspeicher · Entladeuntergrenze",
    **{f"forecast_day_{i}": f"PV-Prognose Tag {i}" for i in range(1, 8)},
}
LEARNING_LABELS = {"inverter":"AC-Wechselrichterleistung", "garage":"PV Garage", "shed":"PV Schuppen", "temperature":"Außentemperatur", "weather":"HA-Wetterquelle"}
ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")


def display_sources(entities, overrides=None):
    forecast = entities.get("forecast_day") or entities.get("forecast", "").replace("prognose_verbleibende_leistung_heute", "prognose_heute").replace("forecast_remaining_today", "forecast_today")
    suffixes = ["prognose_heute","prognose_morgen",*[f"prognose_tag_{i}" for i in range(3,8)]] if forecast.endswith("prognose_heute") else ["forecast_today","forecast_tomorrow",*[f"forecast_day_{i}" for i in range(3,8)]]
    days = [forecast.removesuffix(suffixes[0])+suffix if forecast.endswith(suffixes[0]) else forecast for suffix in suffixes]
    return {**ANNUAL_SOURCES, "grid_export_daily":"sensor.tagesexport", "car_range":"sensor.schorschi_batteriereichweite", "car_session_energy":"sensor.schorschi_ladeenergie_hinzugefugt", "pv_daily":entities.get("pv_daily") or entities.get("pv_power", "").replace("eingangsleistung","tagesertrag"),
        "benefit_garage_energy":"sensor.garage_pv_sonoff_energy_total",
        "benefit_shed_energy":"sensor.schuppen_pv_sonoff_energy_total",
        "benefit_export_energy":"sensor.power_meter_exportierte_energie",
        "garage_daily":"sensor.garage_pv_sonoff_energy_today", "shed_daily":"sensor.schuppen_pv_sonoff_energy_today", "grid_import_daily":"sensor.tagesimport",
        "roof_daily":"sensor.sum_dach_tagesertrag", "total_consumption":"sensor.real_tagesverbrauch",
        "battery_min_soc":"number.batterien_entlade_ende_ladestand",
        **{f"forecast_day_{i}":value for i,value in enumerate(days,1)}, **(overrides or {})}


def validate_mapping(hass, values, current, defaults):
    """Validate changed IDs only; existing unavailable mappings remain editable."""
    for key, value in values.items():
        if key not in defaults or not isinstance(value,str) or not ENTITY_ID.fullmatch(value):
            raise ValueError(f"Ungültige Zuordnung: {key}")
        if value == current.get(key):
            continue
        domain = defaults[key].split('.')[0]
        if value.split('.')[0] != domain or hass.states.get(value) is None:
            raise ValueError(f"{key}: vorhandene Entität aus {domain} erforderlich")

        units = {"car_range":("km","mi"),"car_session_energy":("kWh","Wh"),"house_soc":("%",),"car_soc":("%",),"car_limit":("%",),"battery_min_soc":("%",),
            "car_current":("A",),"temperature":("°C",),
            **{k:("W","kW") for k in ("pv_power","battery_power","grid_power","wallbox_power","discharge_limit","inverter","garage","shed")},
            **{k:("Wh","kWh") for k in ("garage_daily","shed_daily","grid_import_daily","grid_export_daily","forecast","pv_daily","roof_daily","total_consumption","benefit_garage_energy","benefit_shed_energy","benefit_export_energy",*ANNUAL_SOURCES,*[f"forecast_day_{i}" for i in range(1,8)])}}
        state=hass.states.get(value)
        if key in units and state.attributes.get("unit_of_measurement") not in units[key]:
            raise ValueError(f"{key}: Einheit muss {' / '.join(units[key])} sein")
