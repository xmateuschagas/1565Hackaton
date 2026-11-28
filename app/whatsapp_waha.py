"""Canal WhatsApp via WAHA (conector auto-hospedado, isolado na rede interna do Fala Aí).

O número é dedicado à ouvidoria: qualquer mensagem privada inicia o atendimento (sem gatilho).
O gestor entra com "#gestor <senha>" e passa a falar com o Orquestrador e receber avisos automáticos.

Travas de segurança:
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

from . import atendente, db, geo, orquestrador, registro
from .security_integrity import checar_credenciais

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


def _presenca(acao: str, chat_id: str):
    try:
        _waha(f"/api/{acao}", {"session": "default", "chatId": chat_id})
    except Exception:  # noqa: BLE001 - indicador visual: falhar não pode travar a resposta
        pass


def responder_humanizado(chat_id: str, texto: str, inicio: float):
    """Boas práticas de chatbot: marca como lida, mostra 'digitando…' e espera um tempo proporcional ao texto."""
    alvo = min(1.2 + len(texto) / 90, 4.5)  # ~1,2 s a 4,5 s
    restante = alvo - (time.time() - inicio)
    if restante > 0:
        time.sleep(restante)
    _presenca("stopTyping", chat_id)
    enviar_texto(chat_id, texto)


_ultimas_opcoes: dict[str, list[str]] = {}
NUMEROS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]


def _formatar(r: dict, chat: str = "") -> str:
    texto = r["resposta"]
    ops = [o for o in r.get("opcoes_rapidas") or [] if "localiza" not in o.lower() and o != "Fazer outra denúncia"][:5]
    if any("localiza" in o.lower() for o in r.get("opcoes_rapidas") or []):
        texto += "\n\n📎 Você também pode mandar a *localização* pelo clipe do WhatsApp."
    if chat:
        _ultimas_opcoes[chat] = ops
    if ops:
        texto += "\n\n" + "\n".join(f"{NUMEROS[i]} {o}" for i, o in enumerate(ops))
        texto += "\n_Responda com o número ou escreva com suas palavras._"
    if r.get("status") == "finalizada":
        texto += "\n\nPara consultar o andamento: https://falaai.microtecon.com.br\nPara uma nova denúncia, é só mandar outra mensagem."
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


def ativo() -> bool:
    return bool(os.getenv("WAHA_API_KEY"))


def _seguro(fn, *a):
    if not ativo():
        return
    try:
        fn(*a)
    except Exception as e:  # noqa: BLE001
        log.warning("whatsapp: falha ao enviar aviso: %s", e)


def notificar_gestores(texto: str):
    """Mensagem automática para todos os gestores que entraram pelo WhatsApp."""
    def _go():
        for chat in db.gestores_whatsapp():
            _seguro(enviar_texto, chat, texto)
    threading.Thread(target=_go, daemon=True).start()


def notificar_cidadao(protocolo: str, texto: str):
    """Mensagem automática ao cidadão que fez a denúncia pelo WhatsApp."""
    chat = db.chat_do_protocolo(protocolo)
    if chat:
        threading.Thread(target=_seguro, args=(enviar_texto, chat, texto), daemon=True).start()


# ---------------- modo gestor ----------------
_hist_gestor: dict[str, list] = defaultdict(list)
RX_DECISAO = re.compile(r"^(confirmar|reencaminhar)\s+(DEN-\d{4}-\d{4})(?:\s+para\s+(.+))?$", re.I)
AJUDA_GESTOR = ("👔 *Modo gestor ativo.* Você vai receber aqui os casos críticos e os alertas do Agente Sentinela.\n"
                "Comandos:\n• *briefing* — panorama das últimas 24h\n• *pendentes* — o que depende de você\n"
                "• *confirmar DEN-2026-0001*\n• *reencaminhar DEN-2026-0001 para Meio Ambiente*\n"
                "• qualquer pergunta em linguagem natural\n• *#sairgestor* — sair do modo gestor")


def _md_whats(t: str) -> str:
    t = re.sub(r"\*\*(.+?)\*\*", r"*\1*", t)
    t = re.sub(r"^#{1,3}\s*(.+)$", r"*\1*", t, flags=re.M)
    return re.sub(r"^\s*[-*]\s+", "• ", t, flags=re.M)[:3800]


def _gestor(chat: str, texto: str):
    baixo = texto.lower().strip()
    if baixo in ("#sairgestor", "#sair gestor"):
        db.remover_gestor_whatsapp(chat)
        return enviar_texto(chat, "Você saiu do modo gestor. 👋")
    m = RX_DECISAO.match(texto.strip())
    if m:
        acao, prot, destino = m.group(1).lower(), m.group(2).upper(), (m.group(3) or "").strip()
        esfera = next((e for e in db.ESFERAS if destino and destino.lower() in e.lower()), None)
        quem = (db.obter_perfil().get("nome") or "Gestor") + " via WhatsApp"
        try:
            d = registro.decidir_denuncia(prot, acao, esfera, "decidido pelo WhatsApp", quem)
            return enviar_texto(chat, f"✅ Registrado: *{prot}* segue com *{d['esfera_final_roteada']}*. "
                                      "O cidadão foi avisado (se veio pelo WhatsApp).")
        except (LookupError, ValueError) as e:
            return enviar_texto(chat, f"Não consegui: {e}. Ex.: *reencaminhar {prot} para Meio Ambiente*")
    pedido = {"briefing": "Me dê o briefing das últimas 24h, ranqueado por criticidade, com o plano de ação.",
              "pendentes": "Quais casos estão esperando a minha decisão e por quê?"}.get(baixo, texto)
    r = orquestrador.conversar(_hist_gestor[chat][-10:], pedido)
    _hist_gestor[chat] += [{"role": "user", "text": pedido}, {"role": "model", "text": r["resposta"]}]
    ferr = sorted({f["ferramenta"] for f in r["ferramentas"]})
    enviar_texto(chat, _md_whats(r["resposta"]) + (f"\n\n_🔧 consultei: {', '.join(ferr)}_" if ferr else ""))


def processar(evento: dict):
    p = evento.get("payload") or {}
    chat = p.get("from") or ""
    if p.get("fromMe") or not chat or chat.endswith(("@g.us", "@broadcast", "@newsletter")):
        return
    texto = (p.get("body") or "").strip()

    # ---- entrada e uso do modo gestor ----
    if texto.lower().startswith("#gestor"):
        senha = texto[7:].strip()
        if checar_credenciais(os.getenv("GESTOR_USER", ""), senha):
            db.registrar_gestor_whatsapp(chat, os.getenv("GESTOR_USER", "gestor"))
            db.log(None, "Canal WhatsApp", "gestor_entrou", {"chat": chat[-8:]})
            enviar_texto(chat, AJUDA_GESTOR)
        else:
            time.sleep(1)
            enviar_texto(chat, "Senha inválida. Use: *#gestor <senha>*")
        return
    if chat in db.gestores_whatsapp():
        try:
            _gestor(chat, texto)
        except Exception as e:  # noqa: BLE001
            log.warning("whatsapp gestor: %s", e)
            enviar_texto(chat, "Tive uma instabilidade agora. Pode repetir?")
        return

    # ---- cidadão: qualquer mensagem privada inicia o atendimento ----
    inicio = time.time()
    _presenca("sendSeen", chat)
    _presenca("startTyping", chat)
    sid = f"wa:{chat}"
    agora_s, j = time.time(), _janela[chat]
    while j and j[0] < agora_s - JANELA_S:
        j.popleft()
    if len(j) >= MAX_MSGS:
        return
    j.append(agora_s)

    texto = GATILHO.sub("", texto).strip()
    # resposta numérica ("1", "2", "1️⃣") vira a opção correspondente
    num = texto.replace("\ufe0f", "").replace("\u20e3", "").strip().rstrip(".")
    ops = _ultimas_opcoes.get(chat) or []
    if num.isdigit() and 1 <= int(num) <= len(ops):
        texto = ops[int(num) - 1]
    loc = p.get("location") or (p.get("_data") or {}).get("location") or {}
    if loc.get("latitude") is not None and loc.get("longitude") is not None:
        texto = geo.mensagem_localizacao(float(loc["latitude"]), float(loc["longitude"]))
    audio, imagem, exif = _baixar_midia(p) if p.get("hasMedia") else (None, None, False)
    try:
        r = atendente.conversar(sid, "whatsapp", texto[:4000], audio, imagem, exif)
        responder_humanizado(chat, _formatar(r, chat), inicio)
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
