"""Transforma a localização enviada pelo chat (lat/lon) em endereço legível (OpenStreetMap Nominatim)."""
import json
import urllib.parse
import urllib.request


def endereco_aproximado(lat: float, lon: float) -> str | None:
    q = urllib.parse.urlencode({"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2",
                                "addressdetails": 1, "accept-language": "pt-BR", "zoom": 18})
    req = urllib.request.Request(f"https://nominatim.openstreetmap.org/reverse?{q}",
                                 headers={"User-Agent": "FalaAi-Ouvidoria/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            a = json.load(r).get("address", {})
    except Exception:  # noqa: BLE001
        return None
    rua = a.get("road") or a.get("pedestrian") or a.get("footway")
    partes = [", ".join(x for x in (rua, a.get("house_number")) if x),
              a.get("suburb") or a.get("neighbourhood") or a.get("quarter"),
              a.get("city") or a.get("town") or a.get("municipality")]
    texto = " - ".join(p for p in partes if p)
    return texto or None


def mensagem_localizacao(lat: float, lon: float) -> str:
    end = endereco_aproximado(lat, lon)
    coords = f"{lat:.5f}, {lon:.5f}"
    return (f"📍 Minha localização: {end} (coordenadas {coords})" if end
            else f"📍 Minha localização: coordenadas {coords}")
