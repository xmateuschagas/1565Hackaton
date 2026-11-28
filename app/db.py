"""Camada de dados (SQLite). Tudo que os agentes decidem fica registrado aqui."""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

DB_PATH = os.getenv("DB_PATH", "/app/dados/ouvidoria.db")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/dados/uploads")

ESFERAS = [
    "Saúde (SMS)",
    "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)",
    "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)",
    "Conservação e Obras (SECONSERVA / SMO)",
    "Iluminação Pública (Rioluz)",
    "Transportes e Trânsito (SMTR / CET-Rio)",
    "Educação (SME)",
    "Assistência Social (SMAS)",
    "Defesa Civil",
    "Concessionária / Serviço Externo",
]
# nomes usados nas primeiras denúncias: continuam válidos na leitura e são convertidos na entrada
ESFERAS_LEGADO = {
    "Saúde": "Saúde (SMS)",
    "Segurança e Violência": "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)",
    "Meio Ambiente": "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)",
    "Obras e Infraestrutura": "Conservação e Obras (SECONSERVA / SMO)",
}


def normalizar_esfera(nome: str | None) -> str | None:
    """Converte nomes antigos para os atuais; devolve o próprio nome se já for atual ou 'Não sei'."""
    if not nome:
        return nome
    return ESFERAS_LEGADO.get(nome.strip(), nome.strip())
NAO_SEI = "Não sei"
URGENCIAS = ["BAIXO", "MÉDIO", "ALTO", "CRÍTICO"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS denuncias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    protocolo TEXT UNIQUE,
    criado_em TEXT NOT NULL,
    status TEXT NOT NULL,                 -- processando | encaminhada | aguardando_gestor | erro
    esfera_informada_cidadao TEXT NOT NULL,
    esfera_final_roteada TEXT,
    houve_reroteamento INTEGER DEFAULT 0,
    motivo_roteamento TEXT,
    esferas_alerta TEXT,                  -- JSON list
    nivel_urgencia TEXT,
    sintese_fatos TEXT,
    localizacao_identificada TEXT,
    relato_texto TEXT,
    transcricao_audio TEXT,
    descricao_imagem TEXT,
    confianca REAL,
    motivo_revisao_humana TEXT,
    audio_path TEXT,
    imagem_path TEXT,
    onde TEXT,
    quando TEXT,
    risco_imediato TEXT,
    contato TEXT,                         -- só se o cidadão quiser retorno; nunca vai para a IA
    pii_mascarada TEXT,                   -- JSON list
    exif_removido INTEGER DEFAULT 0,
    hash_anterior TEXT,
    hash_registro TEXT,
    assinatura_hmac TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    denuncia_id INTEGER,
    criado_em TEXT NOT NULL,
    agente TEXT NOT NULL,
    acao TEXT NOT NULL,
    detalhe TEXT                          -- JSON
);
CREATE TABLE IF NOT EXISTS perfil_gestor (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    nome TEXT,
    cargo TEXT,
    tom TEXT,
    atualizado_em TEXT
);
CREATE TABLE IF NOT EXISTS sessoes_chat (
    session_id TEXT PRIMARY KEY,
    canal TEXT NOT NULL,                  -- web | whatsapp
    historico TEXT,                       -- JSON list
    dados TEXT,                           -- JSON dict: esfera, texto, onde, quando, risco_imediato, contato
    audio_path TEXT,
    imagem_path TEXT,
    exif_removido INTEGER DEFAULT 0,
    status TEXT NOT NULL,                 -- coletando | finalizada
    protocolo TEXT,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    tipo TEXT NOT NULL,                   -- sla_critico | padrao | risco_cruzado
    severidade TEXT NOT NULL,             -- BAIXO | MÉDIO | ALTO | CRÍTICO
    titulo TEXT NOT NULL,
    mensagem TEXT NOT NULL,
    acao_sugerida TEXT,
    protocolos TEXT,                      -- JSON list
    assinatura TEXT UNIQUE,               -- evita alerta repetido para o mesmo conjunto
    status TEXT NOT NULL,                 -- novo | reconhecido | descartado
    decidido_por TEXT,
    decidido_em TEXT,
    nota_gestor TEXT
);
CREATE TABLE IF NOT EXISTS protocolos_whatsapp (
    protocolo TEXT PRIMARY KEY,
    chat_id TEXT NOT NULL                 -- fica fora da trilha de auditoria e da IA
);
CREATE TABLE IF NOT EXISTS gestores_whatsapp (
    chat_id TEXT PRIMARY KEY,
    usuario TEXT,
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS planos_acao (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    status TEXT NOT NULL,                 -- rascunho | aprovado | rejeitado
    titulo TEXT,
    protocolos TEXT,                      -- JSON list
    problema TEXT,
    causa TEXT,
    risco TEXT,
    frentes TEXT,                         -- JSON list
    decidido_por TEXT,
    decidido_em TEXT,
    nota_gestor TEXT
);
"""


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def desde(horas: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat(timespec="seconds")


def init():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with conn() as c:
        c.executescript(SCHEMA)
        # migrações retrocompatíveis: colunas novas fora do selo de integridade
        for coluna in ("encaminhamento_externo TEXT", "orientacao_externa TEXT"):
            try:
                c.execute(f"ALTER TABLE denuncias ADD COLUMN {coluna}")
            except sqlite3.OperationalError:
                pass  # já existe


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _row(r):
    if r is None:
        return None
    d = dict(r)
    for k in ("esferas_alerta", "protocolos", "frentes", "detalhe", "pii_mascarada"):
        if k in d and d[k]:
            try:
                d[k] = json.loads(d[k])
            except (TypeError, ValueError):
                pass
    if "houve_reroteamento" in d:
        d["houve_reroteamento"] = bool(d["houve_reroteamento"])
    return d


# ---------- denúncias ----------

_lock_cadeia = threading.Lock()


def criar_denuncia(esfera: str, texto: str, audio_path: str | None, imagem_path: str | None, **extra) -> dict:
    """Insere e sela a denúncia. O lock garante que dois registros não peguem o mesmo hash_anterior."""
    from .security_integrity import GENESIS, selar
    with _lock_cadeia, conn() as c:
        ult = c.execute("SELECT hash_registro FROM denuncias WHERE hash_registro IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
        extra = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v) for k, v in extra.items()}
        base = {"criado_em": agora(), "status": "processando", "esfera_informada_cidadao": esfera,
                "relato_texto": texto, "audio_path": audio_path, "imagem_path": imagem_path,
                "hash_anterior": ult["hash_registro"] if ult else GENESIS, **extra}
        selo = selar(base)
        base |= {"hash_registro": selo["hash_registro"], "assinatura_hmac": selo["assinatura_hmac"]}
        cols = ", ".join(base)
        cur = c.execute(f"INSERT INTO denuncias ({cols}) VALUES ({', '.join('?' * len(base))})", tuple(base.values()))
        did = cur.lastrowid
        protocolo = f"DEN-{datetime.now().year}-{did:04d}"
        c.execute("UPDATE denuncias SET protocolo=? WHERE id=?", (protocolo, did))
    return obter_denuncia(did)


def hash_do_anterior(did: int) -> str:
    from .security_integrity import GENESIS
    with conn() as c:
        r = c.execute("SELECT hash_registro FROM denuncias WHERE id < ? AND hash_registro IS NOT NULL ORDER BY id DESC LIMIT 1",
                      (did,)).fetchone()
    return r["hash_registro"] if r else GENESIS


def verificar_integridade_registro(d: dict) -> dict:
    from .security_integrity import verificar
    return verificar(d, hash_do_anterior(d["id"]))


def atualizar_denuncia(did: int, **campos):
    if not campos:
        return
    for k in ("esferas_alerta",):
        if k in campos and not isinstance(campos[k], str):
            campos[k] = json.dumps(campos[k], ensure_ascii=False)
    sets = ", ".join(f"{k}=?" for k in campos)
    with conn() as c:
        c.execute(f"UPDATE denuncias SET {sets} WHERE id=?", (*campos.values(), did))


def obter_denuncia(did: int) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM denuncias WHERE id=?", (did,)).fetchone())


def obter_por_protocolo(protocolo: str) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM denuncias WHERE protocolo=?", (protocolo.strip().upper(),)).fetchone())


def listar_denuncias(horas: float | None = None, esfera: str | None = None, status: str | None = None) -> list[dict]:
    q, p = "SELECT * FROM denuncias WHERE 1=1", []
    if horas:
        q += " AND criado_em >= ?"
        p.append(desde(horas))
    if esfera:
        q += " AND esfera_final_roteada = ?"
        p.append(esfera)
    if status:
        q += " AND status = ?"
        p.append(status)
    q += " ORDER BY id DESC"
    with conn() as c:
        return [_row(r) for r in c.execute(q, p).fetchall()]


# ---------- trilha de auditoria ----------

def log(did: int | None, agente: str, acao: str, detalhe=None):
    with conn() as c:
        c.execute(
            "INSERT INTO eventos (denuncia_id, criado_em, agente, acao, detalhe) VALUES (?, ?, ?, ?, ?)",
            (did, agora(), agente, acao, json.dumps(detalhe, ensure_ascii=False) if detalhe is not None else None),
        )


def eventos(did: int) -> list[dict]:
    with conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM eventos WHERE denuncia_id=? ORDER BY id", (did,)).fetchall()]


# ---------- gestor ----------

def obter_perfil() -> dict:
    with conn() as c:
        r = c.execute("SELECT * FROM perfil_gestor WHERE id=1").fetchone()
    return _row(r) or {"nome": None, "cargo": None, "tom": None}


def salvar_perfil(nome: str | None, tom: str | None, cargo: str | None = None):
    atual = obter_perfil()
    with conn() as c:
        c.execute(
            "INSERT INTO perfil_gestor (id, nome, cargo, tom, atualizado_em) VALUES (1, ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET nome=excluded.nome, cargo=excluded.cargo, tom=excluded.tom,"
            " atualizado_em=excluded.atualizado_em",
            (nome or atual.get("nome"), cargo or atual.get("cargo"), tom or atual.get("tom"), agora()),
        )
    return obter_perfil()


def criar_plano(titulo, protocolos, problema, causa, risco, frentes) -> dict:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO planos_acao (criado_em, status, titulo, protocolos, problema, causa, risco, frentes)"
            " VALUES (?, 'rascunho', ?, ?, ?, ?, ?, ?)",
            (agora(), titulo, json.dumps(protocolos, ensure_ascii=False), problema, causa, risco,
             json.dumps(frentes, ensure_ascii=False)),
        )
        pid = cur.lastrowid
    return obter_plano(pid)


def obter_plano(pid: int) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM planos_acao WHERE id=?", (pid,)).fetchone())


def listar_planos() -> list[dict]:
    with conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM planos_acao ORDER BY id DESC").fetchall()]


def decidir_plano(pid: int, status: str, quem: str, nota: str | None):
    with conn() as c:
        c.execute(
            "UPDATE planos_acao SET status=?, decidido_por=?, decidido_em=?, nota_gestor=? WHERE id=?",
            (status, quem, agora(), nota, pid),
        )
    return obter_plano(pid)


# ---------- sessões do chat do cidadão (web e WhatsApp) ----------

SESSAO_EXPIRA_MIN = 30


def _sessao_vazia(session_id: str, canal: str) -> dict:
    return {"session_id": session_id, "canal": canal, "historico": [], "dados": {}, "audio_path": None,
            "imagem_path": None, "exif_removido": False, "status": "coletando", "protocolo": None,
            "atualizado_em": agora()}


def obter_sessao(session_id: str, canal: str = "web") -> dict:
    """Devolve a sessão; se estiver coletando e parada há mais de 30 min, recomeça do zero."""
    with conn() as c:
        r = c.execute("SELECT * FROM sessoes_chat WHERE session_id=?", (session_id,)).fetchone()
    if r is None:
        return _sessao_vazia(session_id, canal)
    s = dict(r)
    s["historico"] = json.loads(s["historico"] or "[]")
    s["dados"] = json.loads(s["dados"] or "{}")
    s["exif_removido"] = bool(s["exif_removido"])
    if s["status"] == "coletando" and s["atualizado_em"] < desde(SESSAO_EXPIRA_MIN / 60):
        resetar_sessao(session_id)
        return _sessao_vazia(session_id, canal)
    return s


def salvar_sessao(s: dict) -> dict:
    s["atualizado_em"] = agora()
    with conn() as c:
        c.execute(
            "INSERT INTO sessoes_chat (session_id, canal, historico, dados, audio_path, imagem_path, exif_removido,"
            " status, protocolo, atualizado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(session_id) DO UPDATE SET canal=excluded.canal, historico=excluded.historico,"
            " dados=excluded.dados, audio_path=excluded.audio_path, imagem_path=excluded.imagem_path,"
            " exif_removido=excluded.exif_removido, status=excluded.status, protocolo=excluded.protocolo,"
            " atualizado_em=excluded.atualizado_em",
            (s["session_id"], s["canal"], json.dumps(s["historico"], ensure_ascii=False),
             json.dumps(s["dados"], ensure_ascii=False), s.get("audio_path"), s.get("imagem_path"),
             int(bool(s.get("exif_removido"))), s["status"], s.get("protocolo"), s["atualizado_em"]),
        )
    return s


def resetar_sessao(session_id: str):
    with conn() as c:
        c.execute("DELETE FROM sessoes_chat WHERE session_id=?", (session_id,))


# ---------- alertas do Agente Sentinela ----------

def criar_alerta(tipo, severidade, titulo, mensagem, acao_sugerida, protocolos, assinatura) -> dict | None:
    with conn() as c:
        try:
            cur = c.execute(
                "INSERT INTO alertas (criado_em, tipo, severidade, titulo, mensagem, acao_sugerida, protocolos,"
                " assinatura, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'novo')",
                (agora(), tipo, severidade, titulo, mensagem, acao_sugerida,
                 json.dumps(protocolos, ensure_ascii=False), assinatura))
        except sqlite3.IntegrityError:
            return None  # já alertado
        aid = cur.lastrowid
    return obter_alerta(aid)


def obter_alerta(aid: int) -> dict | None:
    with conn() as c:
        return _row(c.execute("SELECT * FROM alertas WHERE id=?", (aid,)).fetchone())


def listar_alertas(status: str | None = None) -> list[dict]:
    q, p = "SELECT * FROM alertas", []
    if status:
        q += " WHERE status=?"
        p.append(status)
    with conn() as c:
        return [_row(r) for r in c.execute(q + " ORDER BY id DESC LIMIT 100", p).fetchall()]


def decidir_alerta(aid: int, status: str, quem: str, nota: str | None):
    with conn() as c:
        c.execute("UPDATE alertas SET status=?, decidido_por=?, decidido_em=?, nota_gestor=? WHERE id=?",
                  (status, quem, agora(), nota, aid))
    return obter_alerta(aid)


# ---------- gestores que entraram pelo WhatsApp ----------

def registrar_gestor_whatsapp(chat_id: str, usuario: str):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO gestores_whatsapp (chat_id, usuario, criado_em) VALUES (?, ?, ?)",
                  (chat_id, usuario, agora()))


def remover_gestor_whatsapp(chat_id: str):
    with conn() as c:
        c.execute("DELETE FROM gestores_whatsapp WHERE chat_id=?", (chat_id,))


def gestores_whatsapp() -> list[str]:
    with conn() as c:
        return [r["chat_id"] for r in c.execute("SELECT chat_id FROM gestores_whatsapp").fetchall()]


def vincular_protocolo_whatsapp(protocolo: str, chat_id: str):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO protocolos_whatsapp (protocolo, chat_id) VALUES (?, ?)", (protocolo, chat_id))


def chat_do_protocolo(protocolo: str) -> str | None:
    """Chat de WhatsApp de onde veio a denúncia (para avisar o cidadão)."""
    with conn() as c:
        r = c.execute("SELECT chat_id FROM protocolos_whatsapp WHERE protocolo=?", (protocolo,)).fetchone()
        if not r:  # denúncias anteriores a este vínculo
            r = c.execute("SELECT substr(session_id, 4) AS chat_id FROM sessoes_chat WHERE protocolo=? AND canal='whatsapp'",
                          (protocolo,)).fetchone()
    return r["chat_id"] if r else None
