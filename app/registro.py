"""Pipeline único de registro de denúncia.

Usado tanto pelo formulário (POST /api/denuncias) quanto pelo atendente conversacional
(chat web e WhatsApp), para que a blindagem, o selo e a triagem sejam sempre os mesmos.
"""
import os
import uuid

from . import db, triagem
from .security_integrity import detectar_injection, formatar_codigo, mascarar_pii, remover_exif

MAX_BYTES = 15 * 1024 * 1024


def salvar_bytes(dados: bytes, prefixo: str, ext: str) -> tuple[str, bool]:
    """Grava um anexo no diretório de uploads. Fotos passam pela remoção de EXIF."""
    if len(dados) > MAX_BYTES:
        raise ValueError("Arquivo maior que 15 MB")
    ext = (ext or "").lower()[:6] or (".webm" if prefixo == "audio" else ".jpg")
    if not ext.startswith("."):
        ext = "." + ext
    exif = False
    if prefixo == "imagem":
        limpo, exif = remover_exif(dados)
        if limpo is not dados:
            dados, ext = limpo, ".jpg"
    caminho = os.path.join(db.UPLOAD_DIR, f"{prefixo}-{uuid.uuid4().hex}{ext}")
    with open(caminho, "wb") as f:
        f.write(dados)
    return caminho, exif


def contrato(d: dict, verificar: bool = True) -> dict:
    """Contrato JSON auditável: triagem + selo de integridade recalculado na hora."""
    out = {k: d.get(k) for k in (
        "protocolo", "status", "esfera_informada_cidadao", "esfera_final_roteada", "houve_reroteamento",
        "motivo_roteamento", "esferas_alerta", "nivel_urgencia", "sintese_fatos", "localizacao_identificada",
        "transcricao_audio", "descricao_imagem", "confianca", "motivo_revisao_humana", "onde", "quando",
        "risco_imediato", "pii_mascarada", "exif_removido", "encaminhamento_externo", "orientacao_externa")}
    out["timestamp_utc"] = d.get("criado_em")
    out["relato_sanitizado_lgpd"] = d.get("relato_texto")
    out["identificado"] = bool(d.get("contato"))
    out["exif_removido"] = bool(d.get("exif_removido"))
    if verificar:
        out["integridade"] = db.verificar_integridade_registro(d)
    return out


def registrar(esfera: str, texto: str = "", onde: str = "", quando: str = "", risco_imediato: str = "",
              contato: str = "", audio_path: str | None = None, imagem_path: str | None = None,
              exif: bool = False, canal: str = "Portal Cidadão") -> dict:
    """Sanitiza, sela, registra e dispara a triagem multiagente. Bloqueante (chamar em threadpool)."""
    esfera = db.normalizar_esfera(esfera)
    if esfera not in db.ESFERAS + [db.NAO_SEI]:
        esfera = db.NAO_SEI
    # Blindagem LGPD: nada com CPF/telefone/e-mail/placa é gravado no relato nem enviado à IA
    achados, limpos = [], {}
    for k, v in (("texto", texto), ("onde", onde), ("quando", quando), ("risco_imediato", risco_imediato)):
        limpos[k], a = mascarar_pii((v or "").strip()[:4000])
        achados += [f"{k}: {x}" for x in a]
    contato = (contato or "").strip()[:200]
    d = db.criar_denuncia(esfera, limpos["texto"], audio_path, imagem_path,
                          onde=limpos["onde"], quando=limpos["quando"], risco_imediato=limpos["risco_imediato"],
                          contato=contato or None, pii_mascarada=achados, exif_removido=int(exif))
    db.log(d["id"], canal, "denuncia_recebida",
           {"esfera_informada": esfera, "anonima": not contato, "tem_audio": bool(audio_path),
            "tem_foto": bool(imagem_path)})
    db.log(d["id"], "Blindagem LGPD", "sanitizacao",
           {"pii_mascarada": achados, "exif_removido": exif, "relato_isolado_em_tags": True})
    db.log(d["id"], "Selo de Integridade", "registro_selado",
           {"hash_anterior": d["hash_anterior"], "hash_registro": d["hash_registro"],
            "codigo_verificacao": formatar_codigo(d["hash_registro"])})
    suspeitos = detectar_injection(" ".join(limpos.values()))
    if suspeitos:
        db.log(d["id"], "Blindagem Anti-Injection", "tentativa_prompt_injection", {"trechos": suspeitos})
    d = triagem.processar(d["id"])
    if suspeitos and d.get("status") != "erro":
        # o código não confia na triagem de um relato que tentou manipular os agentes: o humano decide
        motivo = "; ".join(x for x in [d.get("motivo_revisao_humana"), "possível tentativa de manipular os agentes (prompt injection)"] if x)
        db.atualizar_denuncia(d["id"], status="aguardando_gestor", motivo_revisao_humana=motivo)
        d = db.obter_denuncia(d["id"])
    from . import sentinela, whatsapp_waha
    if d.get("status") == "aguardando_gestor":
        whatsapp_waha.notificar_gestores(
            f"🚨 *Novo caso para sua decisão*\n*{d['protocolo']}* · {d.get('nivel_urgencia')} · {d.get('esfera_final_roteada')}\n"
            f"{d.get('sintese_fatos') or ''}\n📍 {d.get('localizacao_identificada') or d.get('onde') or '-'}\n"
            f"_Motivo:_ {d.get('motivo_revisao_humana')}\n\nResponda *confirmar {d['protocolo']}* ou "
            f"*reencaminhar {d['protocolo']} para <secretaria>*.")
    sentinela.disparar(f"nova denúncia {d['protocolo']}")
    return d


def decidir_denuncia(protocolo: str, acao: str, esfera: str | None, nota: str | None, quem: str) -> dict:
    """Decisão humana do gestor (painel ou WhatsApp). Registra na trilha e avisa o cidadão."""
    d = db.obter_por_protocolo(protocolo)
    if not d:
        raise LookupError("Protocolo não encontrado")
    campos = {"status": "encaminhada"}
    esfera = db.normalizar_esfera(esfera)
    if acao == "reencaminhar":
        if esfera not in db.ESFERAS:
            raise ValueError("Esfera inválida")
        campos |= {"esfera_final_roteada": esfera,
                   "houve_reroteamento": int(esfera != d["esfera_informada_cidadao"]),
                   "motivo_roteamento": f"Corrigido pelo gestor {quem}: {nota or 'sem nota'}"}
    elif acao != "confirmar":
        raise ValueError("acao deve ser 'confirmar' ou 'reencaminhar'")
    db.atualizar_denuncia(d["id"], **campos)
    db.log(d["id"], f"Gestor ({quem})", f"decisao_humana_{acao}",
           {"esfera_anterior": d["esfera_final_roteada"],
            "esfera_final": campos.get("esfera_final_roteada", d["esfera_final_roteada"]), "nota": nota})
    from . import whatsapp_waha
    sec = campos.get("esfera_final_roteada", d["esfera_final_roteada"])
    whatsapp_waha.notificar_cidadao(
        protocolo, f"📢 *Atualização da sua denúncia {protocolo}*\nA equipe da ouvidoria analisou o caso e ele segue "
                   f"com a secretaria de *{sec}*.\nAcompanhe: https://falaai.microtecon.com.br")
    return db.obter_por_protocolo(protocolo)


def linha_do_tempo(d: dict) -> list[dict]:
    """Linha do tempo em linguagem simples para o cidadão, montada a partir da trilha de auditoria."""
    evs = db.eventos(d["id"])
    quando = lambda acao: next((e["criado_em"] for e in evs if e["acao"] == acao), None)  # noqa: E731
    passos = [{"titulo": "Recebemos sua denúncia", "quando": d["criado_em"], "estado": "feito"}]
    passos.append({"titulo": "Seus dados pessoais foram protegidos e a denúncia foi selada",
                   "quando": quando("registro_selado") or d["criado_em"], "estado": "feito"})
    analise = quando("analise_recebida")
    passos.append({"titulo": "Analisada pelos agentes da ouvidoria", "quando": analise,
                   "estado": "feito" if analise else "atual"})
    if d.get("esfera_final_roteada"):
        passos.append({"titulo": f"Encaminhada para a secretaria de {d['esfera_final_roteada']}",
                       "quando": quando("encaminhamento_automatico") or quando("pedido_revisao_humana"),
                       "estado": "feito"})
    plano = next((p for p in db.listar_planos()
                  if p["status"] == "aprovado" and d["protocolo"] in (p.get("protocolos") or [])), None)
    decisao = next((e for e in reversed(evs) if e["acao"].startswith("decisao_humana_")), None)
    if decisao:
        titulo = ("Confirmada pela equipe da ouvidoria" if decisao["acao"].endswith("confirmar")
                  else f"Ajustada pela equipe da ouvidoria para {d.get('esfera_final_roteada')}")
        passos.append({"titulo": titulo, "quando": decisao["criado_em"], "estado": "feito"})
    elif d["status"] == "aguardando_gestor":
        passos.append({"titulo": "Avaliada pela equipe da ouvidoria" if plano else "Em análise prioritária pela equipe da ouvidoria",
                       "quando": plano["decidido_em"] if plano else None, "estado": "feito" if plano else "atual"})
    if plano:
        passos.append({"titulo": f"Providência definida: {plano['titulo']}", "quando": plano["decidido_em"],
                       "estado": "feito"})
    else:
        passos.append({"titulo": "Providência definida pela prefeitura", "quando": None,
                       "estado": "atual" if decisao or d["status"] == "encaminhada" else "pendente"})
    return passos


def visao_publica(d: dict) -> dict:
    """O que qualquer pessoa com o protocolo pode ver: sem relato, sem trilha técnica, sem mídia."""
    c = contrato(d)
    return {k: c.get(k) for k in ("protocolo", "status", "esfera_final_roteada", "nivel_urgencia", "timestamp_utc",
                                  "integridade", "encaminhamento_externo", "orientacao_externa")} | {
        "criado_em": d["criado_em"], "linha_do_tempo": linha_do_tempo(d)}
