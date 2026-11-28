"""Cliente Gemini compartilhado pelos agentes."""
import json
import os
import time

from google import genai
from google.genai import types

MODELO = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# reserva usada se o principal falhar ou estourar o timeout (provedor sobrecarregado)
RESERVA = os.getenv("GEMINI_MODEL_RESERVA", "gemini-3.1-flash-lite")
TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "45000"))
_client = None


def client() -> genai.Client:
    global _client
    if _client is None:
        chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not chave:
            raise RuntimeError("GEMINI_API_KEY não configurada")
        _client = genai.Client(api_key=chave, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
    return _client


def gerar_json(sistema: str, partes: list, schema: dict, temperatura: float = 0.2) -> dict:
    """Chamada com saída estruturada (contrato JSON estrito). Tenta de novo em erro transitório."""
    cfg = types.GenerateContentConfig(
        system_instruction=sistema,
        temperature=temperatura,
        response_mime_type="application/json",
        response_json_schema=schema,
    )
    ultimo = None
    for tentativa, modelo in enumerate((MODELO, RESERVA, MODELO)):
        try:
            r = client().models.generate_content(model=modelo, contents=partes, config=cfg)
            return json.loads(r.text)
        except Exception as e:  # noqa: BLE001 - qualquer falha do provedor vira nova tentativa
            ultimo = e
            time.sleep(1.5 * (tentativa + 1))
    raise RuntimeError(f"Falha no modelo após 3 tentativas: {ultimo}")


def gerar(contents, config):
    """generate_content com troca para o modelo reserva em caso de falha."""
    try:
        return client().models.generate_content(model=MODELO, contents=contents, config=config)
    except Exception:  # noqa: BLE001
        return client().models.generate_content(model=RESERVA, contents=contents, config=config)
