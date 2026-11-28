import os
import re
from pathlib import Path

import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import atendente, db, orquestrador, registro, triagem
from .security_integrity import (checar_credenciais, checar_segredo_webhook, criar_token_gestor,
                                 validar_token_gestor)

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Ouvidoria Inteligente — Orquestrador Multiagente de Denúncias")


@app.on_event("startup")
def _startup():
    db.init()


_contrato = registro.contrato


def exigir_gestor(authorization: str = Header("")) -> str:
    """Dependência: exige Authorization: Bearer <token> válido do gestor."""
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    usuario = validar_token_gestor(token)
    if not usuario:
        raise HTTPException(401, "Login do gestor necessário", headers={"WWW-Authenticate": "Bearer"})
    return usuario


class Login(BaseModel):
    usuario: str = Field(max_length=128)
    senha: str = Field(max_length=512)


@app.post("/api/auth/login")
def login(c: Login):
    if not checar_credenciais(c.usuario, c.senha):
        time.sleep(1)  # freia força bruta
        raise HTTPException(401, "Usuário ou senha inválidos")
    return {"access_token": criar_token_gestor(c.usuario), "usuario": c.usuario}


async def _salvar(arq: UploadFile | None, prefixo: str, *, exigir_foto_sanitizada=False) -> tuple[str | None, bool]:
    if not arq or not arq.filename:
        return None, False
    dados = await arq.read(registro.MAX_BYTES + 1)
    if not dados:
        return None, False
    if len(dados) > registro.MAX_BYTES:
        raise HTTPException(413, "Arquivo maior que 15 MB")
    try:
        return await run_in_threadpool(registro.salvar_bytes, dados, prefixo, Path(arq.filename).suffix,
                                       exigir_foto_sanitizada=exigir_foto_sanitizada)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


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
    d = await run_in_threadpool(registro.registrar, esfera, texto, onde, quando, risco_imediato, contato,
                                audio_path, imagem_path, exif)
    return _contrato(d)


@app.post("/api/cidadao/chat")
async def cidadao_chat(
    session_id: str = Form(...),
    mensagem: str = Form(""),
    audio: UploadFile | None = File(None),
    imagem: UploadFile | None = File(None),
):
    """Chat do cidadão (web): o Agente Atendente pergunta passo a passo e registra no fim."""
    if not _validar_session_id(session_id):
        raise HTTPException(422, "session_id inválido")
    if len(mensagem) > 4000:
        raise HTTPException(422, "Mensagem maior que 4.000 caracteres")
    if audio and not (audio.content_type or "").startswith("audio/"):
        raise HTTPException(422, "Envie um arquivo de áudio")
    if imagem and imagem.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(422, "Envie uma foto JPEG, PNG ou WebP")
    audio_path, _ = await _salvar(audio, "audio")
    try:
        imagem_path, exif = await _salvar(imagem, "imagem", exigir_foto_sanitizada=True)
    except Exception:
        if audio_path:
            db.apagar_rascunho(audio_path)
        raise
    return await run_in_threadpool(atendente.conversar, "web:" + session_id, "web", mensagem,
                                   audio_path, imagem_path, exif)


def _validar_session_id(valor):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{16,80}", valor))


class Reset(BaseModel):
    session_id: str


@app.post("/api/cidadao/chat/reset")
def cidadao_reset(r: Reset):
    if not _validar_session_id(r.session_id):
        raise HTTPException(422, "session_id inválido")
    return atendente.resetar("web:" + r.session_id)


# ---------------- WhatsApp (ponte fina: o OpenBot repassa a mensagem e devolve a resposta) ----------------
_wa_janela: dict[str, deque] = defaultdict(deque)
WA_MAX_MSGS, WA_JANELA_S = 30, 600


class MsgWhatsApp(BaseModel):
    remetente: str = Field(alias="from", max_length=64)
    text: str = Field(default="", max_length=4000)


@app.post("/api/webhooks/whatsapp")
async def webhook_whatsapp(m: MsgWhatsApp, x_webhook_secret: str = Header("")):
    if not checar_segredo_webhook(x_webhook_secret):
        raise HTTPException(401, "Segredo do webhook inválido")
    vazio = {"reply": "", "finalizado": False, "protocolo": None, "codigo_verificacao": None}
    remetente = m.remetente.strip().lower()
    if remetente.endswith(("@g.us", "@broadcast")):
        return vazio
    remetente = remetente.removesuffix("@s.whatsapp.net")
    if not re.fullmatch(r"[1-9][0-9]{7,14}", remetente):
        raise HTTPException(422, "Remetente inválido")
    permitidos = {item.strip() for item in os.getenv("WHATSAPP_ALLOWED_SENDERS", "").split(",") if item.strip()}
    if permitidos and remetente not in permitidos:
        return vazio
    # trava anti-abuso: no máximo 30 mensagens a cada 10 min por número
    agora_s = time.monotonic()
    if len(_wa_janela) >= 2048 and remetente not in _wa_janela:
        for numero, mensagens in list(_wa_janela.items()):
            if not mensagens or mensagens[-1] < agora_s - WA_JANELA_S:
                del _wa_janela[numero]
        if len(_wa_janela) >= 2048:
            return vazio
    janela = _wa_janela[remetente]
    while janela and janela[0] < agora_s - WA_JANELA_S:
        janela.popleft()
    if len(janela) >= WA_MAX_MSGS:
        return {"reply": "Recebemos muitas mensagens seguidas. Aguarde alguns minutos e tente de novo.",
                "finalizado": False, "protocolo": None, "codigo_verificacao": None}
    janela.append(agora_s)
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
    if not (authorization.lower().startswith("bearer ") and validar_token_gestor(authorization[7:])):
        selo = db.verificar_integridade_registro(d)
        return {k: d.get(k) for k in ("protocolo", "status", "esfera_informada_cidadao", "esfera_final_roteada",
                                      "houve_reroteamento", "criado_em")} | {
            "integridade": {"status_auditoria": selo["status_auditoria"], "problemas": []}}
    return _detalhe_gestor(d)


def _detalhe_gestor(d):
    return _contrato(d) | {"relato_texto": d["relato_texto"], "criado_em": d["criado_em"], "tem_audio": bool(d["audio_path"]),
                           "tem_foto": bool(d["imagem_path"]), "trilha": db.eventos(d["id"])}


@app.get("/api/denuncias/{protocolo}/midia/{tipo}")
def midia(protocolo: str, tipo: str, _g: str = Depends(exigir_gestor)):
    d = db.obter_por_protocolo(protocolo)
    caminho = d and d.get({"audio": "audio_path", "foto": "imagem_path"}.get(tipo, ""))
    if not caminho or not os.path.exists(caminho):
        raise HTTPException(404)
    # Arquivos legados podem ter extensão arbitrária. Nunca sirva conteúdo ativo na origem do painel.
    tipos = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
             ".wav": "audio/wav", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
             ".mp4": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac", ".webm": "audio/webm"}
    mime = tipos.get(Path(caminho).suffix.lower(), "application/octet-stream")
    if not mime.startswith("image/" if tipo == "foto" else "audio/"):
        mime = "application/octet-stream"
    return FileResponse(caminho, media_type=mime, headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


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
    return _detalhe_gestor(db.obter_denuncia(d["id"]))


class Chat(BaseModel):
    mensagem: str
    historico: list[dict] = []


@app.post("/api/orquestrador")
async def chat(c: Chat, _g: str = Depends(exigir_gestor)):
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


# ---------------- SPA (React) ----------------
if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")


@app.get("/{caminho:path}", include_in_schema=False)
def spa(caminho: str):
    if caminho == "api" or caminho.startswith("api/") or caminho == "assets" or caminho.startswith("assets/"):
        raise HTTPException(404)
    alvo = (STATIC / caminho).resolve()
    if caminho and alvo.is_file() and STATIC.resolve() in alvo.parents:
        return FileResponse(alvo)
    indice = STATIC / "index.html"
    if not indice.exists():
        raise HTTPException(503, "Frontend não compilado: rode `npm run build` em frontend/ e copie dist/ para app/static")
    return FileResponse(indice)
