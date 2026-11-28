"""Canal WhatsApp via WAHA (conector auto-hospedado, isolado na rede interna do Fala Aí).

Travas de segurança para uso com número pessoal:
- só entra no fluxo quem mandar #falaai ou #ouvidoria (conversas pessoais são ignoradas);
- grupos, status, canais e mensagens enviadas pelo próprio número são ignorados;
- limite de mensagens por número; #sair encerra.
"""
import json
import logging
import os
import re
import threading
import time
import urllib.request
from collections import defaultdict, deque

from . import atendente, db, geo, registro

log = logging.getLogger("whatsapp")
WAHA_URL = os.getenv("WAHA_URL", "http://waha:3000").rstrip("/")
GATILHO = re.compile(r"#\s*(falaai|fala\s*a[ií]|ouvidoria)\b", re.I)
_janela: dict[str, deque] = defaultdict(deque)
MAX_MSGS, JANELA_S = 30, 600


def _waha(caminho: str, dados: dict | None = None, bruto: bool = False):
    req = urllib.request.Request(f"{WAHA_URL}{caminho}", data=json.dumps(dados).encode() if dados is not None else None,
                                 headers={"X-Api-Key": os.getenv("WAHA_API_KEY", ""), "Content-Type": "application/json"},
                                 method="POST" if dados is not None else "GET")
    with urllib.request.urlopen(req, timeout=30) as r:
        corpo = r.read()
        return corpo if bruto else (json.loads(corpo) if corpo else {})


def enviar_texto(chat_id: str, texto: str):
    _waha("/api/sendText", {"session": "default", "chatId": chat_id, "text": texto})


def _formatar(r: dict) -> str:
    texto = r["resposta"]
    ops = [o for o in r.get("opcoes_rapidas") or [] if "localiza" not in o.lower() and o != "Fazer outra denúncia"]
    if any("localiza" in o.lower() for o in r.get("opcoes_rapidas") or []):
        texto += "\n\n📎 Você também pode mandar a *localização* pelo clipe do WhatsApp."
    if ops:
        texto += "\n\n_Responda:_ " + " · ".join(f"*{o}*" for o in ops)
    if r.get("status") == "finalizada":
        texto += "\n\nPara consultar o andamento: https://falaai.microtecon.com.br\nPara uma nova denúncia, mande *#falaai*."
    return texto


def _baixar_midia(payload: dict) -> tuple[str | None, str | None, bool]:
    m = payload.get("media") or {}
    url, mime = m.get("url"), (m.get("mimetype") or "")
    if not url:
        return None, None, False
    caminho = url.split("://", 1)[-1].split("/", 1)[-1]
    try:
        dados = _waha("/" + caminho, bruto=True)
    except Exception as e:  # noqa: BLE001
        log.warning("whatsapp: falha ao baixar mídia: %s", e)
        return None, None, False
    if mime.startswith("audio"):
        p, _ = registro.salvar_bytes(dados, "audio", ".ogg")
        return p, None, False
    if mime.startswith("image"):
        p, exif = registro.salvar_bytes(dados, "imagem", ".jpg")
        return None, p, exif
    return None, None, False


def processar(evento: dict):
    p = evento.get("payload") or {}
    chat = p.get("from") or ""
    if p.get("fromMe") or not chat or chat.endswith(("@g.us", "@broadcast", "@newsletter")):
        return
    texto = (p.get("body") or "").strip()
    sid = f"wa:{chat}"
    sessao = db.obter_sessao(sid, "whatsapp")
    ativa = sessao["status"] == "coletando" and bool(sessao["historico"])
    if not ativa and not GATILHO.search(texto):
        return  # conversa pessoal do dono do número: não é com a ouvidoria
    agora_s, j = time.time(), _janela[chat]
    while j and j[0] < agora_s - JANELA_S:
        j.popleft()
    if len(j) >= MAX_MSGS:
        return
    j.append(agora_s)

    texto = GATILHO.sub("", texto).strip()
    loc = p.get("location") or (p.get("_data") or {}).get("location") or {}
    if loc.get("latitude") is not None and loc.get("longitude") is not None:
        texto = geo.mensagem_localizacao(float(loc["latitude"]), float(loc["longitude"]))
    audio, imagem, exif = _baixar_midia(p) if p.get("hasMedia") else (None, None, False)
    try:
        r = atendente.conversar(sid, "whatsapp", texto[:4000], audio, imagem, exif)
        enviar_texto(chat, _formatar(r))
    except Exception as e:  # noqa: BLE001
        log.warning("whatsapp: falha ao processar: %s", e)
        try:
            enviar_texto(chat, "Desculpe, tive uma instabilidade agora. Pode repetir a última mensagem?")
        except Exception:  # noqa: BLE001
            pass


def receber(evento: dict):
    if evento.get("event") != "message":
        return
    threading.Thread(target=processar, args=(evento,), daemon=True).start()
