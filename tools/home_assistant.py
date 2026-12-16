"""Tool Home Assistant: luci per area. Richiede HA_URL e HA_TOKEN (token di accesso a lungo termine)."""
import os, re

import httpx

AREA_RE = re.compile(r"^[a-z0-9_]+$")


def _url() -> str:
    return os.getenv("HA_URL", "http://homeassistant.local:8123")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['HA_TOKEN']}", "Content-Type": "application/json"}


async def _area_lights(http: httpx.AsyncClient, area: str) -> list[str]:
    if not AREA_RE.match(area):
        raise ValueError(f"nome area non valido: {area}")
    tpl = "{{ area_entities('" + area + "') | join(',') }}"
    r = await http.post(f"{_url()}/api/template", headers=_headers(), json={"template": tpl})
    r.raise_for_status()
    return [e.strip() for e in r.text.split(",") if e.strip().startswith("light.")]


async def ha_set_light_area(area: str, rgb: list[int], brightness_pct: int = -1) -> dict:
    """Imposta colore RGB (3 valori 0-255) e, se indicata, luminosità 1-100 delle luci di un'area Home Assistant.
    Esempio: blu profondo = [0, 0, 139]. brightness_pct -1 = non modificare."""
    if len(rgb) != 3 or not all(0 <= c <= 255 for c in rgb):
        return {"error": "rgb deve avere 3 valori tra 0 e 255"}
    async with httpx.AsyncClient(timeout=10) as http:
        lights = await _area_lights(http, area)
        if not lights:
            return {"error": f"nessuna luce nell'area {area}"}
        data = {"entity_id": lights, "rgb_color": rgb}
        if brightness_pct != -1:
            data["brightness_pct"] = brightness_pct
        r = await http.post(f"{_url()}/api/services/light/turn_on", headers=_headers(), json=data)
        r.raise_for_status()
    return {"ok": True, "luci": lights}


async def ha_turn_off_area(area: str) -> dict:
    """Spegne tutte le luci di un'area Home Assistant."""
    async with httpx.AsyncClient(timeout=10) as http:
        lights = await _area_lights(http, area)
        if not lights:
            return {"error": f"nessuna luce nell'area {area}"}
        r = await http.post(f"{_url()}/api/services/light/turn_off", headers=_headers(),
                            json={"entity_id": lights})
        r.raise_for_status()
    return {"ok": True, "spente": lights}


# Esempio di azione che richiede approvazione: il wrapper la mette in coda.
ha_turn_off_area.requires_approval = True

TOOLS = [ha_set_light_area, ha_turn_off_area]
