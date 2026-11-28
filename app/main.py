import os
from pathlib import Path

import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import atendente, db, geo, orquestrador, registro, sentinela, triagem, whatsapp_waha
from .security_integrity import (checar_credenciais, checar_segredo_webhook, criar_token_gestor,
                                 validar_token_gestor)

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Ouvidoria Inteligente — Orquestrador Multiagente de Denúncias")


@app.on_event("startup")
def _startup():
    db.init()
    if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
        sentinela.iniciar_ronda()


_contrato = registro.contrato


def exigir_gestor(authorization: str = Header("")) -> str:
    """Dependência: exige Authorization: Bearer <token> válido do gestor."""
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    usuario = validar_token_gestor(token)
    if not usuario:
        raise HTTPException(401, "Login do gestor necessário", headers={"WWW-Authenticate": "Bearer"})
    return usuario


class Login(BaseModel):
    usuario: str
    senha: str


@app.post("/api/auth/login")
def login(c: Login):
    if not checar_credenciais(c.usuario, c.senha):
        time.sleep(1)  # freia força bruta
        raise HTTPException(401, "Usuário ou senha inválidos")
    return {"access_token": criar_token_gestor(c.usuario), "usuario": c.usuario}


async def _salvar(arq: UploadFile | None, prefixo: str) -> tuple[str | None, bool]:
    if not arq or not arq.filename:
        return None, False
    dados = await arq.read()
    if not dados:
        return None, False
    try:
        return registro.salvar_bytes(dados, prefixo, Path(arq.filename).suffix)
    except ValueError as e:
        raise HTTPException(413, str(e)) from e


@app.get("/api/health")
def health():
    return {"ok": True, "modelo": __import__("app.llm", fromlist=["MODELO"]).MODELO,
            "chave_configurada": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))}


@app.get("/api/esferas")
def esferas():
    return {"esferas": db.ESFERAS, "competencias": triagem.COMPETENCIAS}


@app.post("/api/denuncias")
async def nova_denuncia(
    esfera: str = Form(...),
    texto: str = Form(""),
    onde: str = Form(""),
    quando: str = Form(""),
    risco_imediato: str = Form(""),
    contato: str = Form(""),
    audio: UploadFile | None = File(None),
    imagem: UploadFile | None = File(None),
):
    if esfera not in db.ESFERAS + [db.NAO_SEI]:
        raise HTTPException(422, f"Esfera inválida. Use uma de: {db.ESFERAS + [db.NAO_SEI]}")
    audio_path, _ = await _salvar(audio, "audio")
    imagem_path, exif = await _salvar(imagem, "imagem")
    if not texto.strip() and not audio_path and not imagem_path:
        raise HTTPException(422, "Envie pelo menos um relato, um áudio ou uma foto.")
    from starlette.concurrency import run_in_threadpool
    d = await run_in_threadpool(registro.registrar, esfera, texto, onde, quando, risco_imediato, contato,
                                audio_path, imagem_path, exif)
    return _contrato(d)


@app.post("/api/cidadao/chat")
async def cidadao_chat(
    session_id: str = Form(...),
    mensagem: str = Form(""),
    lat: float | None = Form(None),
    lon: float | None = Form(None),
    audio: UploadFile | None = File(None),
    imagem: UploadFile | None = File(None),
):
    """Chat do cidadão (web): o Agente Atendente pergunta passo a passo e registra no fim."""
    from starlette.concurrency import run_in_threadpool
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        mensagem = await run_in_threadpool(geo.mensagem_localizacao, lat, lon)
    if not 8 <= len(session_id) <= 80:
        raise HTTPException(422, "session_id inválido")
    audio_path, _ = await _salvar(audio, "audio")
    imagem_path, exif = await _salvar(imagem, "imagem")
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(atendente.conversar, "web:" + session_id, "web", mensagem[:4000],
                                   audio_path, imagem_path, exif)


class Reset(BaseModel):
    session_id: str


@app.post("/api/cidadao/chat/reset")
def cidadao_reset(r: Reset):
    db.resetar_sessao("web:" + r.session_id)
    return {"ok": True}


# ---------------- WhatsApp (ponte fina: o OpenBot repassa a mensagem e devolve a resposta) ----------------
_wa_janela: dict[str, deque] = defaultdict(deque)
WA_MAX_MSGS, WA_JANELA_S = 30, 600


class MsgWhatsApp(BaseModel):
    remetente: str = Field("", alias="from")
    text: str = ""


@app.post("/api/webhooks/whatsapp")
async def webhook_whatsapp(m: MsgWhatsApp, x_webhook_secret: str = Header("")):
    if not checar_segredo_webhook(x_webhook_secret):
        raise HTTPException(401, "Segredo do webhook inválido")
    remetente = (m.remetente or "").strip()
    if not remetente or remetente.endswith("@g.us") or remetente.endswith("status@broadcast"):
        return {"reply": "", "ignored": True}
    # trava anti-abuso: no máximo 30 mensagens a cada 10 min por número
    agora_s, janela = time.time(), _wa_janela[remetente]
    while janela and janela[0] < agora_s - WA_JANELA_S:
        janela.popleft()
    if len(janela) >= WA_MAX_MSGS:
        return {"reply": "Recebemos muitas mensagens seguidas. Aguarde alguns minutos e tente de novo.",
                "finalizado": False, "protocolo": None, "codigo_verificacao": None}
    janela.append(agora_s)
    from starlette.concurrency import run_in_threadpool
    r = await run_in_threadpool(atendente.conversar, f"wa:{remetente}", "whatsapp", (m.text or "")[:4000])
    den = r.get("denuncia") or {}
    return {"reply": r["resposta"], "finalizado": r["status"] == "finalizada", "protocolo": r.get("protocolo"),
            "codigo_verificacao": (den.get("integridade") or {}).get("codigo_verificacao")}


@app.get("/api/auditoria")
def auditoria(_g: str = Depends(exigir_gestor)):
    """Recalcula o selo de TODOS os registros e confere cada elo da cadeia."""
    regs = sorted(db.listar_denuncias(), key=lambda d: d["id"])
    res = [{"protocolo": d["protocolo"], **db.verificar_integridade_registro(d)} for d in regs]
    violados = [r for r in res if r["status_auditoria"] != "INTEGRO"]
    return {"total": len(res), "integros": len(res) - len(violados), "violados": violados,
            "cadeia_integra": not violados}


@app.get("/api/verificar/{codigo}")
def verificar_codigo(codigo: str):
    """O cidadão confere o recibo: o código de 12 dígitos tem que bater com um registro íntegro."""
    alvo = codigo.replace("-", "").strip().upper()
    for d in db.listar_denuncias():
        if d.get("hash_registro") and d["hash_registro"][:12].upper() == alvo:
            v = db.verificar_integridade_registro(d)
            return {"protocolo": d["protocolo"], "criado_em": d["criado_em"], **v}
    raise HTTPException(404, "Código não encontrado")


@app.get("/api/denuncias")
def listar(horas: float | None = None, status: str | None = None, _g: str = Depends(exigir_gestor)):
    return [_contrato(d) | {"tem_audio": bool(d["audio_path"]), "tem_foto": bool(d["imagem_path"]), "criado_em": d["criado_em"]}
            for d in db.listar_denuncias(horas=horas, status=status)]


@app.get("/api/denuncias/{protocolo}")
def detalhe(protocolo: str, authorization: str = Header("")):
    d = db.obter_por_protocolo(protocolo)
    if not d:
        raise HTTPException(404, "Protocolo não encontrado")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    if not validar_token_gestor(token):
        return registro.visao_publica(d)  # cidadão: linha do tempo simples, sem relato nem trilha técnica
    return _contrato(d) | {"relato_texto": d["relato_texto"], "criado_em": d["criado_em"], "tem_audio": bool(d["audio_path"]),
                           "tem_foto": bool(d["imagem_path"]), "trilha": db.eventos(d["id"]),
                           "linha_do_tempo": registro.linha_do_tempo(d)}


@app.get("/api/denuncias/{protocolo}/midia/{tipo}")
def midia(protocolo: str, tipo: str, token: str = ""):
    if not validar_token_gestor(token):
        raise HTTPException(401, "Login do gestor necessário")
    d = db.obter_por_protocolo(protocolo)
    caminho = d and d.get({"audio": "audio_path", "foto": "imagem_path"}.get(tipo, ""))
    if not caminho or not os.path.exists(caminho):
        raise HTTPException(404)
    return FileResponse(caminho)


class Decisao(BaseModel):
    acao: str                    # confirmar | reencaminhar
    esfera: str | None = None
    nota: str | None = None
    gestor: str | None = None


@app.post("/api/denuncias/{protocolo}/decisao")
def decidir(protocolo: str, dec: Decisao, g: str = Depends(exigir_gestor)):
    d = db.obter_por_protocolo(protocolo)
    if not d:
        raise HTTPException(404, "Protocolo não encontrado")
    quem = dec.gestor or db.obter_perfil().get("nome") or g
    campos = {"status": "encaminhada"}
    if dec.acao == "reencaminhar":
        if dec.esfera not in db.ESFERAS:
            raise HTTPException(422, "Esfera inválida")
        campos |= {"esfera_final_roteada": dec.esfera,
                   "houve_reroteamento": int(dec.esfera != d["esfera_informada_cidadao"]),
                   "motivo_roteamento": f"Corrigido pelo gestor {quem}: {dec.nota or 'sem nota'}"}
    elif dec.acao != "confirmar":
        raise HTTPException(422, "acao deve ser 'confirmar' ou 'reencaminhar'")
    db.atualizar_denuncia(d["id"], **campos)
    db.log(d["id"], f"Gestor ({quem})", f"decisao_humana_{dec.acao}",
           {"esfera_anterior": d["esfera_final_roteada"], "esfera_final": campos.get("esfera_final_roteada", d["esfera_final_roteada"]),
            "nota": dec.nota})
    return detalhe(protocolo, "Bearer " + criar_token_gestor(g))


class Chat(BaseModel):
    mensagem: str
    historico: list[dict] = []


@app.post("/api/orquestrador")
async def chat(c: Chat, _g: str = Depends(exigir_gestor)):
    from starlette.concurrency import run_in_threadpool
    try:
        return await run_in_threadpool(orquestrador.conversar, c.historico, c.mensagem)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Falha no agente orquestrador: {e}") from e


@app.get("/api/perfil")
def perfil(_g: str = Depends(exigir_gestor)):
    return db.obter_perfil()


class Perfil(BaseModel):
    nome: str | None = None
    cargo: str | None = None
    tom: str | None = None


@app.post("/api/perfil")
def salvar_perfil(p: Perfil, _g: str = Depends(exigir_gestor)):
    if p.tom and p.tom not in ("executivo", "técnico", "direto"):
        raise HTTPException(422, "tom deve ser executivo, técnico ou direto")
    return db.salvar_perfil(p.nome, p.tom, p.cargo)


@app.get("/api/planos")
def planos(_g: str = Depends(exigir_gestor)):
    return db.listar_planos()


class DecisaoPlano(BaseModel):
    aprovar: bool
    nota: str | None = None
    gestor: str | None = None


@app.post("/api/planos/{pid}/decisao")
def decidir_plano(pid: int, dec: DecisaoPlano, g: str = Depends(exigir_gestor)):
    if not db.obter_plano(pid):
        raise HTTPException(404)
    quem = dec.gestor or db.obter_perfil().get("nome") or g
    p = db.decidir_plano(pid, "aprovado" if dec.aprovar else "rejeitado", quem, dec.nota)
    db.log(None, f"Gestor ({quem})", "plano_" + p["status"], {"plano_id": pid, "nota": dec.nota})
    return p


@app.get("/api/alertas")
def alertas(status: str | None = None, _g: str = Depends(exigir_gestor)):
    return db.listar_alertas(status)


@app.post("/api/alertas/rodar")
async def alertas_rodar(_g: str = Depends(exigir_gestor)):
    from starlette.concurrency import run_in_threadpool
    novos = await run_in_threadpool(sentinela.rodar, "pedido do gestor")
    return {"novos": novos}


class DecisaoAlerta(BaseModel):
    acao: str  # reconhecer | descartar
    nota: str | None = None


@app.post("/api/alertas/{aid}/decisao")
def decidir_alerta(aid: int, dec: DecisaoAlerta, g: str = Depends(exigir_gestor)):
    if dec.acao not in ("reconhecer", "descartar") or not db.obter_alerta(aid):
        raise HTTPException(422, "acao deve ser 'reconhecer' ou 'descartar'")
    quem = db.obter_perfil().get("nome") or g
    a = db.decidir_alerta(aid, "reconhecido" if dec.acao == "reconhecer" else "descartado", quem, dec.nota)
    db.log(None, f"Gestor ({quem})", f"alerta_{a['status']}", {"alerta_id": aid, "nota": dec.nota})
    return a


@app.post("/api/webhooks/waha")
async def webhook_waha(evento: dict, segredo: str = ""):
    """Eventos do conector WAHA (rede interna). Responde na hora e processa em segundo plano."""
    if not checar_segredo_webhook(segredo):
        raise HTTPException(401, "Segredo do webhook inválido")
    whatsapp_waha.receber(evento)
    return {"ok": True}


@app.get("/api/whatsapp/parear", include_in_schema=False)
def whatsapp_parear(token: str = ""):
    """Página de pareamento do número (só gestor): mostra o QR do WhatsApp e se atualiza sozinha."""
    from fastapi.responses import HTMLResponse
    if not validar_token_gestor(token):
        raise HTTPException(401, "Login do gestor necessário")
    return HTMLResponse(f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Parear WhatsApp</title><body style="font-family:sans-serif;text-align:center;background:#081326;color:#fff;padding:20px">
<h2>Fala Aí · Parear WhatsApp</h2><p id=st>Carregando…</p><img id=qr style="background:#fff;padding:12px;border-radius:12px;max-width:90vw">
<p style="opacity:.8">WhatsApp → ⋮ → Aparelhos conectados → Conectar aparelho</p>
<script>
async function tick(){{const r=await fetch('/api/whatsapp/status?token={token}');const j=await r.json();
document.getElementById('st').textContent='Status: '+j.status;
if(j.status==='WORKING'){{document.getElementById('qr').remove();document.getElementById('st').textContent='✅ Conectado! Pode fechar esta página.';return;}}
document.getElementById('qr').src='/api/whatsapp/qr?token={token}&t='+Date.now();setTimeout(tick,8000);}}
tick();</script>""")


@app.get("/api/whatsapp/qr", include_in_schema=False)
def whatsapp_qr(token: str = ""):
    from fastapi.responses import Response
    from .waha_admin import call
    if not validar_token_gestor(token):
        raise HTTPException(401)
    st, corpo = call("/api/default/auth/qr?format=image", bruto=True)
    if st != 200 or not isinstance(corpo, bytes):
        raise HTTPException(409, "QR indisponível (sessão já conectada ou iniciando)")
    return Response(corpo, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/api/whatsapp/status", include_in_schema=False)
def whatsapp_status(token: str = ""):
    import json as _json
    from .waha_admin import call
    if not validar_token_gestor(token):
        raise HTTPException(401)
    st, corpo = call("/api/sessions?all=true")
    try:
        sess = _json.loads(corpo)[0]
        return {"status": sess.get("status"), "numero": (sess.get("me") or {}).get("id")}
    except Exception:  # noqa: BLE001
        return {"status": f"indisponível ({st})"}


# ---------------- SPA (React) ----------------
if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")


@app.get("/{caminho:path}", include_in_schema=False)
def spa(caminho: str):
    if caminho.startswith("api/"):
        raise HTTPException(404)
    alvo = (STATIC / caminho).resolve()
    if caminho and alvo.is_file() and STATIC.resolve() in alvo.parents:
        return FileResponse(alvo)
    indice = STATIC / "index.html"
    if not indice.exists():
        raise HTTPException(503, "Frontend não compilado: rode `npm run build` em frontend/ e copie dist/ para app/static")
    return FileResponse(indice)
