"""Agente Sentinela: trabalha sozinho, sem ninguém pedir.

Roda depois de cada denúncia registrada e a cada SENTINELA_INTERVALO_MIN minutos. Ele:
1. Vigia prazos: caso CRÍTICO esperando decisão do gestor há mais de SENTINELA_SLA_MIN minutos vira alerta.
2. Procura padrões nas últimas 24h com o modelo: vários relatos do mesmo local ou tema, problema
   recorrente, risco que envolve mais de uma secretaria (ex.: lixo hospitalar perto de escola).
3. Publica alertas no painel do gestor com a ação sugerida. Não executa nada: o gestor reconhece ou descarta.
Cada alerta é validado pelo código (protocolos precisam existir) e deduplicado por assinatura.
"""
import hashlib
import logging
import os
import threading
import time
from datetime import datetime, timezone

from . import db
from .llm import gerar_json

SLA_MIN = float(os.getenv("SENTINELA_SLA_MIN", "15"))
INTERVALO_MIN = float(os.getenv("SENTINELA_INTERVALO_MIN", "5"))
AGENTE = "Agente Sentinela"
_lock = threading.Lock()
log = logging.getLogger("sentinela")

SCHEMA = {
    "type": "object",
    "properties": {
        "alertas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": ["padrao", "risco_cruzado"]},
                    "severidade": {"type": "string", "enum": db.URGENCIAS},
                    "titulo": {"type": "string", "description": "Curto, ex.: '3 relatos de alagamento no Méier'."},
                    "mensagem": {"type": "string", "description": "O que foi percebido e por que importa (2 frases)."},
                    "acao_sugerida": {"type": "string", "description": "Ação concreta, com a secretaria responsável."},
                    "protocolos": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["tipo", "severidade", "titulo", "mensagem", "acao_sugerida", "protocolos"],
            },
        }
    },
    "required": ["alertas"],
}

SISTEMA = (
    "Você é o Agente Sentinela da ouvidoria municipal. Analise as denúncias das últimas 24h e aponte SOMENTE o que "
    "um gestor precisa saber agora e que não é óbvio olhando um caso isolado:\n"
    "Todo alerta precisa ligar PELO MENOS 2 denúncias (casos isolados já são tratados pela triagem).\n"
    "- padrao: 2 ou mais denúncias do mesmo local/bairro/rua ou do mesmo problema (indício de causa comum).\n"
    "- risco_cruzado: um caso que exige ação conjunta de mais de uma secretaria ou que expõe grupo vulnerável "
    "(escola, creche, idosos, hospital).\n"
    "Use apenas os protocolos fornecidos. Não invente fatos. Se não houver nada relevante, devolva lista vazia. "
    "Máximo de 3 alertas. Português do Brasil."
)


def _assinatura(tipo: str, protocolos: list[str], extra: str = "") -> str:
    return hashlib.sha256(f"{tipo}|{','.join(sorted(protocolos))}|{extra}".encode()).hexdigest()[:32]


def _hora_brasilia(iso: str) -> str:
    from zoneinfo import ZoneInfo
    return datetime.fromisoformat(iso).astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%H:%M")


def _minutos_desde(iso: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds() / 60


def vigiar_prazos() -> list[dict]:
    novos = []
    for d in db.listar_denuncias(status="aguardando_gestor"):
        if d.get("nivel_urgencia") != "CRÍTICO":
            continue
        espera = _minutos_desde(d["criado_em"])
        if espera < SLA_MIN:
            continue
        a = db.criar_alerta(
            "sla_critico", "CRÍTICO",
            f"{d['protocolo']}: caso crítico sem decisão há {int(espera)} min",
            f"{d.get('sintese_fatos') or 'Caso crítico'} ({d.get('localizacao_identificada') or 'local não informado'}). "
            f"Aguardando decisão desde {_hora_brasilia(d['criado_em'])}.",
            f"Confirmar ou reencaminhar agora para {d.get('esfera_final_roteada')}.",
            [d["protocolo"]], _assinatura("sla", [d["protocolo"]]))
        if a:
            db.log(d["id"], AGENTE, "alerta_prazo", {"alerta_id": a["id"], "minutos_esperando": int(espera)})
            novos.append(a)
    return novos


def procurar_padroes() -> list[dict]:
    itens = [d for d in db.listar_denuncias(horas=24) if d["status"] != "erro"]
    if len(itens) < 2:
        return []
    linhas = [f"{d['protocolo']} | {d.get('esfera_final_roteada')} | {d.get('nivel_urgencia')} | "
              f"{d.get('localizacao_identificada') or d.get('onde')} | {d.get('sintese_fatos')}" for d in itens[:60]]
    existentes = [a for a in db.listar_alertas() if a["tipo"] in ("padrao", "risco_cruzado")]
    ja = "\n".join(f"- {a['titulo']} ({', '.join(a['protocolos'] or [])})" for a in existentes[:20]) or "(nenhum)"
    r = gerar_json(SISTEMA, ["Denúncias (protocolo | secretaria | urgência | local | fatos):\n" + "\n".join(linhas)
                             + f"\n\nAlertas já emitidos (não repita; só alerte de novo se surgirem casos novos):\n{ja}"],
                   SCHEMA, temperatura=0.1)
    validos = {d["protocolo"]: d for d in itens}
    novos = []
    for al in r.get("alertas", [])[:3]:
        prots = sorted({p for p in al["protocolos"] if p in validos})
        if len(prots) < 2:
            continue  # o código confere o trabalho do modelo
        conj = set(prots)
        cobertos = set().union(*[set(a["protocolos"] or []) for a in existentes]) if existentes else set()
        if conj <= cobertos:
            continue  # nada de novo: não repete alerta
        for antigo in existentes:  # o novo engloba um alerta aberto: o antigo é substituído
            if antigo["status"] == "novo" and set(antigo["protocolos"] or []) <= conj:
                db.decidir_alerta(antigo["id"], "substituido", AGENTE, "Englobado por um alerta mais completo")
        a = db.criar_alerta(al["tipo"], al["severidade"], al["titulo"], al["mensagem"], al["acao_sugerida"],
                            prots, _assinatura(al["tipo"], prots))
        if a:
            for p in prots:
                db.log(validos[p]["id"], AGENTE, "alerta_padrao", {"alerta_id": a["id"], "titulo": al["titulo"]})
            novos.append(a)
            existentes.append(a)
    return novos


def rodar(motivo: str = "ronda") -> list[dict]:
    if not _lock.acquire(blocking=False):
        return []
    try:
        novos = vigiar_prazos()
        try:
            novos += procurar_padroes()
        except Exception as e:  # noqa: BLE001
            log.warning("sentinela: falha na análise de padrões: %s", e)
        if novos:
            db.log(None, AGENTE, "ronda", {"motivo": motivo, "alertas_novos": [a["id"] for a in novos]})
            from . import whatsapp_waha
            for a in novos:
                whatsapp_waha.notificar_gestores(
                    f"🛰️ *Alerta do Agente Sentinela* · {a['severidade']}\n*{a['titulo']}*\n{a['mensagem']}\n"
                    f"_Sugestão:_ {a.get('acao_sugerida') or '-'}\nCasos: {', '.join(a.get('protocolos') or [])}")
        return novos
    finally:
        _lock.release()


def disparar(motivo: str):
    threading.Thread(target=rodar, args=(motivo,), daemon=True).start()


def iniciar_ronda():
    def loop():
        while True:
            time.sleep(INTERVALO_MIN * 60)
            try:
                rodar("ronda periódica")
            except Exception as e:  # noqa: BLE001
                log.warning("sentinela: %s", e)
    threading.Thread(target=loop, daemon=True).start()
