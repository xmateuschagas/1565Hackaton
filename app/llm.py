"""Cliente Gemini compartilhado pelos agentes."""
import json
import os
import time

from google import genai
from google.genai import types

MODELO = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
_client = None


def client() -> genai.Client:
    global _client
    if _client is None:
        chave = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not chave:
            raise RuntimeError("GEMINI_API_KEY não configurada")
        _client = genai.Client(api_key=chave)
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
    for tentativa in range(3):
        try:
            r = client().models.generate_content(model=MODELO, contents=partes, config=cfg)
            return json.loads(r.text)
        except Exception as e:  # noqa: BLE001 - qualquer falha do provedor vira nova tentativa
            ultimo = e
            time.sleep(1.5 * (tentativa + 1))
    raise RuntimeError(f"Falha no modelo após 3 tentativas: {ultimo}")
