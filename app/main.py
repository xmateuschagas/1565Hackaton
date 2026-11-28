import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, orquestrador, triagem
from .security_integrity import formatar_codigo, mascarar_pii, remover_exif

MAX_BYTES = 15 * 1024 * 1024
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Ouvidoria Inteligente — Orquestrador Multiagente de Denúncias")


@app.on_event("startup")
def _startup():
    db.init()


def _contrato(d: dict, verificar: bool = True) -> dict:
    """Contrato JSON auditável: triagem + selo de integridade recalculado na hora."""
    out = {k: d.get(k) for k in (
        "protocolo", "status", "esfera_informada_cidadao", "esfera_final_roteada", "houve_reroteamento",
        "motivo_roteamento", "esferas_alerta", "nivel_urgencia", "sintese_fatos", "localizacao_identificada",
        "transcricao_audio", "descricao_imagem", "confianca", "motivo_revisao_humana", "onde", "quando",
        "risco_imediato", "pii_mascarada", "exif_removido")}
    out["timestamp_utc"] = d.get("criado_em")
    out["relato_sanitizado_lgpd"] = d.get("relato_texto")
    out["identificado"] = bool(d.get("contato"))
    out["exif_removido"] = bool(d.get("exif_removido"))
    if verificar:
        out["integridade"] = db.verificar_integridade_registro(d)
    return out


async def _salvar(arq: UploadFile | None, prefixo: str) -> tuple[str | None, bool]:
    if not arq or not arq.filename:
        return None, False
    dados = await arq.read()
    if not dados:
        return None, False
    if len(dados) > MAX_BYTES:
        raise HTTPException(413, "Arquivo maior que 15 MB")
    ext = (Path(arq.filename).suffix or "").lower()[:6]
    if not ext:
        ext = ".webm" if prefixo == "audio" else ".jpg"
    exif = False
    if prefixo == "imagem":
        limpo, exif = remover_exif(dados)
        if limpo is not dados:
            dados, ext = limpo, ".jpg"
    caminho = os.path.join(db.UPLOAD_DIR, f"{prefixo}-{uuid.uuid4().hex}{ext}")
    with open(caminho, "wb") as f:
        f.write(dados)
    return caminho, exif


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
    # Blindagem LGPD: nada com CPF/telefone/e-mail/placa é gravado no relato nem enviado à IA
    achados = []
    limpos = {}
    for k, v in (("texto", texto), ("onde", onde), ("quando", quando), ("risco_imediato", risco_imediato)):
        limpos[k], a = mascarar_pii(v.strip()[:4000])
        achados += [f"{k}: {x}" for x in a]
    d = db.criar_denuncia(esfera, limpos["texto"], audio_path, imagem_path,
                          onde=limpos["onde"], quando=limpos["quando"], risco_imediato=limpos["risco_imediato"],
                          contato=contato.strip()[:200] or None, pii_mascarada=achados, exif_removido=int(exif))
    db.log(d["id"], "Portal Cidadão", "denuncia_recebida",
           {"esfera_informada": esfera, "anonima": not contato.strip(), "tem_audio": bool(audio_path),
            "tem_foto": bool(imagem_path)})
    db.log(d["id"], "Blindagem LGPD", "sanitizacao",
           {"pii_mascarada": achados, "exif_removido": exif, "relato_isolado_em_tags": True})
    db.log(d["id"], "Selo de Integridade", "registro_selado",
           {"hash_anterior": d["hash_anterior"], "hash_registro": d["hash_registro"],
            "codigo_verificacao": formatar_codigo(d["hash_registro"])})
    from starlette.concurrency import run_in_threadpool
    d = await run_in_threadpool(triagem.processar, d["id"])
    return _contrato(d)


@app.get("/api/auditoria")
def auditoria():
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
def listar(horas: float | None = None, status: str | None = None):
    return [_contrato(d) | {"tem_audio": bool(d["audio_path"]), "tem_foto": bool(d["imagem_path"]), "criado_em": d["criado_em"]}
            for d in db.listar_denuncias(horas=horas, status=status)]


@app.get("/api/denuncias/{protocolo}")
def detalhe(protocolo: str):
    d = db.obter_por_protocolo(protocolo)
    if not d:
        raise HTTPException(404, "Protocolo não encontrado")
    return _contrato(d) | {"relato_texto": d["relato_texto"], "criado_em": d["criado_em"], "tem_audio": bool(d["audio_path"]),
                           "tem_foto": bool(d["imagem_path"]), "trilha": db.eventos(d["id"])}


@app.get("/api/denuncias/{protocolo}/midia/{tipo}")
def midia(protocolo: str, tipo: str):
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
def decidir(protocolo: str, dec: Decisao):
    d = db.obter_por_protocolo(protocolo)
    if not d:
        raise HTTPException(404, "Protocolo não encontrado")
    quem = dec.gestor or db.obter_perfil().get("nome") or "Gestor"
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
    return detalhe(protocolo)


class Chat(BaseModel):
    mensagem: str
    historico: list[dict] = []


@app.post("/api/orquestrador")
@app.post("/api/chat")
async def chat(c: Chat):
    from starlette.concurrency import run_in_threadpool
    try:
        return await run_in_threadpool(orquestrador.conversar, c.historico, c.mensagem)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Falha no agente orquestrador: {e}") from e


@app.get("/api/perfil")
def perfil():
    return db.obter_perfil()


class Perfil(BaseModel):
    nome: str | None = None
    cargo: str | None = None
    tom: str | None = None


@app.post("/api/perfil")
def salvar_perfil(p: Perfil):
    if p.tom and p.tom not in ("executivo", "técnico", "direto"):
        raise HTTPException(422, "tom deve ser executivo, técnico ou direto")
    return db.salvar_perfil(p.nome, p.tom, p.cargo)


@app.get("/api/planos")
def planos():
    return db.listar_planos()


class DecisaoPlano(BaseModel):
    aprovar: bool
    nota: str | None = None
    gestor: str | None = None


@app.post("/api/planos/{pid}/decisao")
def decidir_plano(pid: int, dec: DecisaoPlano):
    if not db.obter_plano(pid):
        raise HTTPException(404)
    quem = dec.gestor or db.obter_perfil().get("nome") or "Gestor"
    p = db.decidir_plano(pid, "aprovado" if dec.aprovar else "rejeitado", quem, dec.nota)
    db.log(None, f"Gestor ({quem})", "plano_" + p["status"], {"plano_id": pid, "nota": dec.nota})
    return p


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
