"""Tool meteo: previsioni di oggi con Open-Meteo (nessuna chiave API)."""
import datetime as dt

import httpx

TZ = "Europe/Rome"

# Codici meteo WMO (Open-Meteo) -> descrizione in italiano.
WMO_IT = {
    0: "cielo sereno", 1: "prevalentemente sereno", 2: "parzialmente nuvoloso", 3: "coperto",
    45: "nebbia", 48: "nebbia con brina",
    51: "pioviggine leggera", 53: "pioviggine moderata", 55: "pioviggine intensa",
    56: "pioviggine gelata leggera", 57: "pioviggine gelata intensa",
    61: "pioggia leggera", 63: "pioggia moderata", 65: "pioggia forte",
    66: "pioggia gelata leggera", 67: "pioggia gelata forte",
    71: "neve leggera", 73: "neve moderata", 75: "neve forte", 77: "granuli di neve",
    80: "rovesci leggeri", 81: "rovesci moderati", 82: "rovesci violenti",
    85: "rovesci di neve leggeri", 86: "rovesci di neve forti",
    95: "temporale", 96: "temporale con grandine leggera", 99: "temporale con grandine forte",
}


def descrizione_wmo(code: int) -> str:
    return WMO_IT.get(int(code), f"condizione sconosciuta (codice {code})")


async def get_weather_today(city: str) -> dict:
    """Restituisce le previsioni di oggi per una città: temperature min/max,
    probabilità di pioggia e weather_code (codice WMO)."""
    async with httpx.AsyncClient(timeout=10) as http:
        geo = (await http.get("https://geocoding-api.open-meteo.com/v1/search",
                              params={"name": city, "count": 1, "language": "it"})).json()
        if not geo.get("results"):
            return {"error": f"città non trovata: {city}"}
        place = geo["results"][0]
        fc = (await http.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": TZ,
            "forecast_days": 1,
        })).json()
    d = fc["daily"]
    return {
        "city": place["name"],
        "date": d["time"][0] or dt.date.today().isoformat(),
        "weather_code": d["weather_code"][0],
        # descrizione già in italiano: usala così com'è, non reinterpretare il codice
        "descrizione_meteo": descrizione_wmo(d["weather_code"][0]),
        "t_min": d["temperature_2m_min"][0],
        "t_max": d["temperature_2m_max"][0],
        "prob_pioggia_percent": d["precipitation_probability_max"][0],
    }


TOOLS = [get_weather_today]
