"""Camada de Ingestão e Triagem Especialista.

Fluxo (cada passo grava um evento na trilha de auditoria):
  1. Agente Receptor da esfera escolhida pelo cidadão: transcreve o áudio, descreve a foto,
     extrai os fatos e avalia se o caso é da sua competência.
  2. Se não for, o Roteador Semântico reclassifica para a esfera real.
  3. O Agente da esfera de destino revisa o encaminhamento e pode recusá-lo.
  4. Política de revisão humana: casos CRÍTICOS, baixa confiança ou conflito entre agentes
     ficam em "aguardando_gestor" até o gestor confirmar ou corrigir.
"""
import mimetypes
import os
import subprocess

from google.genai import types

from . import db
from .llm import gerar_json
from .security_integrity import AVISO_INJECTION, isolar_relato, mascarar_pii

CONFIANCA_MINIMA = float(os.getenv("CONFIANCA_MINIMA", "0.6"))

COMPETENCIAS = {
    "Saúde": "Unidades de saúde, atendimento médico, falta de remédios, vigilância sanitária, focos de dengue, "
             "surtos, saúde mental, riscos sanitários a pessoas.",
    "Segurança e Violência": "Violência urbana, agressões, assaltos, tiroteios, violência doméstica, ameaças, "
                             "tráfico, vandalismo, iluminação ligada a insegurança, Guarda Municipal.",
    "Meio Ambiente": "Descarte irregular de lixo ou resíduos, poluição de rios e córregos, desmatamento, poda e queda "
                     "de árvores, maus-tratos a animais, queimadas, esgoto a céu aberto em área natural.",
    "Obras e Infraestrutura": "Buracos em vias, calçadas, bueiros, drenagem, alagamentos, iluminação pública queimada, "
                              "pontes, encostas, sinalização, obras paradas.",
}

GUIA_URGENCIA = (
    "CRÍTICO: risco imediato à vida ou integridade, crianças/idosos expostos, crime em andamento, material "
    "perigoso. ALTO: risco relevante nas próximas horas/dias. MÉDIO: problema real sem risco imediato. "
    "BAIXO: incômodo ou melhoria."
)

SCHEMA_RECEPTOR = {
    "type": "object",
    "properties": {
        "transcricao_audio": {"type": "string", "description": "Transcrição fiel do áudio. Vazio se não houver áudio."},
        "descricao_imagem": {"type": "string", "description": "O que a foto mostra de fato. Vazio se não houver foto."},
        "sintese_fatos": {"type": "string", "description": "Fatos em 1-2 frases, sem opinião."},
        "localizacao_identificada": {"type": "string", "description": "Endereço/referência citada. 'Não informada' se ausente."},
        "pertence_a_minha_esfera": {"type": "boolean"},
        "justificativa": {"type": "string"},
        "nivel_urgencia": {"type": "string", "enum": db.URGENCIAS},
        "confianca": {"type": "number", "description": "0 a 1: quão seguro você está da avaliação de competência."},
        "inconsistencias": {"type": "string", "description": "Contradições entre texto, áudio e foto. Vazio se nenhuma."},
    },
    "required": ["transcricao_audio", "descricao_imagem", "sintese_fatos", "localizacao_identificada",
                 "pertence_a_minha_esfera", "justificativa", "nivel_urgencia", "confianca", "inconsistencias"],
}

SCHEMA_ROTEADOR = {
    "type": "object",
    "properties": {
        "esfera_final_roteada": {"type": "string", "enum": db.ESFERAS},
        "motivo_roteamento": {"type": "string"},
        "esferas_alerta": {"type": "array", "items": {"type": "string", "enum": db.ESFERAS},
                           "description": "Outras secretarias que devem ser alertadas (pode ser vazio)."},
        "confianca": {"type": "number"},
    },
    "required": ["esfera_final_roteada", "motivo_roteamento", "esferas_alerta", "confianca"],
}

SCHEMA_REVISOR = {
    "type": "object",
    "properties": {
        "aceita": {"type": "boolean"},
        "comentario": {"type": "string"},
        "nivel_urgencia_revisado": {"type": "string", "enum": db.URGENCIAS},
    },
    "required": ["aceita", "comentario", "nivel_urgencia_revisado"],
}

FORMATOS_AUDIO_OK = {"audio/wav", "audio/x-wav", "audio/mp3", "audio/mpeg", "audio/aiff", "audio/aac",
                     "audio/ogg", "audio/flac"}


def _parte_audio(caminho: str) -> types.Part:
    mime = mimetypes.guess_type(caminho)[0] or "audio/webm"
    if mime not in FORMATOS_AUDIO_OK:
        # webm/m4a/3gp de celular: normaliza para ogg/opus mono antes de mandar ao modelo
        saida = caminho.rsplit(".", 1)[0] + ".norm.ogg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", caminho, "-ac", "1", "-c:a", "libopus", saida],
                       check=True, timeout=60)
        caminho, mime = saida, "audio/ogg"
    with open(caminho, "rb") as f:
        return types.Part.from_bytes(data=f.read(), mime_type=mime)


def _parte_imagem(caminho: str) -> types.Part:
    mime = mimetypes.guess_type(caminho)[0] or "image/jpeg"
    with open(caminho, "rb") as f:
        return types.Part.from_bytes(data=f.read(), mime_type=mime)


def _sistema_geral() -> str:
    return (
        "Você é o Agente de Triagem Geral da ouvidoria municipal. O cidadão não soube indicar a secretaria. "
        "Secretarias: " + "; ".join(f"{k}: {v}" for k, v in COMPETENCIAS.items()) + "\n"
        f"Critério de urgência: {GUIA_URGENCIA}\n{AVISO_INJECTION}\n"
        "Extraia os fatos e marque pertence_a_minha_esfera=false para que o Roteador decida a secretaria. "
        "Não invente fatos. Português do Brasil."
    )


def _sistema_esfera(esfera: str) -> str:
    return (
        f"Você é o Agente Especialista da secretaria de {esfera} da ouvidoria municipal. "
        f"Competência da sua secretaria: {COMPETENCIAS[esfera]}\n"
        "Outras secretarias: " + "; ".join(f"{k}: {v}" for k, v in COMPETENCIAS.items() if k != esfera) + "\n"
        f"Critério de urgência: {GUIA_URGENCIA}\n{AVISO_INJECTION}\n"
        "A escolha de secretaria feita pelo cidadão é só um palpite: faça a sua própria análise. "
        "Use somente o que está no relato, no áudio e na foto. Não invente fatos, nomes ou endereços. "
        "Responda em português do Brasil."
    )


def processar(did: int) -> dict:
    d = db.obter_denuncia(did)
    esfera_origem = d["esfera_informada_cidadao"]
    try:
        # ---- 1. Agente Receptor (ótica da esfera escolhida pelo cidadão) ----
        nao_sabe = esfera_origem == db.NAO_SEI
        relato = (
            f"Palpite de secretaria do cidadão: {esfera_origem}\n"
            + isolar_relato(
                f"O que está acontecendo: {d['relato_texto'] or '(sem texto)'}\n"
                f"Onde: {d.get('onde') or '(não informado)'}\n"
                f"Quando: {d.get('quando') or '(não informado)'}\n"
                f"Risco imediato a pessoas: {d.get('risco_imediato') or '(não informado)'}")
        )
        partes = [relato]
        if d["audio_path"]:
            partes += ["Áudio enviado pelo cidadão:", _parte_audio(d["audio_path"])]
        if d["imagem_path"]:
            partes += ["Foto enviada pelo cidadão:", _parte_imagem(d["imagem_path"])]
        partes.append("Analise o material e avalie se o caso é da competência da sua secretaria.")
        agente_rec = "Agente de Triagem Geral" if nao_sabe else f"Agente {esfera_origem}"
        rec = gerar_json(_sistema_geral() if nao_sabe else _sistema_esfera(esfera_origem), partes, SCHEMA_RECEPTOR)
        if nao_sabe:
            rec["pertence_a_minha_esfera"] = False
        # a transcrição do áudio também pode conter CPF/telefone falados: mascara antes de gravar
        for k in ("transcricao_audio", "sintese_fatos", "descricao_imagem", "localizacao_identificada"):
            rec[k], achados = mascarar_pii(rec[k])
            if achados:
                db.log(did, "Blindagem LGPD", "pii_mascarada_saida_ia", {"campo": k, "achados": achados})
        db.log(did, agente_rec, "analise_recebida", rec)

        pacote = (
            isolar_relato(f"{d['relato_texto'] or '(sem texto)'}\nRisco imediato: {d.get('risco_imediato') or '-'}") + "\n"
            f"Transcrição do áudio: {rec['transcricao_audio'] or '(sem áudio)'}\n"
            f"Descrição da foto: {rec['descricao_imagem'] or '(sem foto)'}\n"
            f"Síntese: {rec['sintese_fatos']}\nLocal: {rec['localizacao_identificada']}"
        )
        esfera_final, motivo, alertas, confianca = esfera_origem, rec["justificativa"], [], rec["confianca"]
        urgencia = rec["nivel_urgencia"]
        conflito = None

        # ---- 2. Roteador Semântico (só se o receptor recusou) ----
        if not rec["pertence_a_minha_esfera"]:
            rot = gerar_json(
                "Você é o Roteador Semântico da ouvidoria municipal. Decida qual secretaria tem competência "
                "PRIMÁRIA sobre o caso e quais devem ser alertadas. " + AVISO_INJECTION + "\n"
                + "\n".join(f"- {k}: {v}" for k, v in COMPETENCIAS.items()),
                [f"Esfera escolhida pelo cidadão: {esfera_origem}\n"
                 f"Parecer do agente de {esfera_origem}: {rec['justificativa']}\n\n{pacote}"],
                SCHEMA_ROTEADOR,
            )
            db.log(did, "Roteador Semântico", "reclassificacao", rot)
            esfera_final, motivo = rot["esfera_final_roteada"], rot["motivo_roteamento"]
            alertas = [e for e in rot["esferas_alerta"] if e != esfera_final]
            confianca = min(confianca, rot["confianca"])

            # ---- 3. Agente da esfera de destino revisa o encaminhamento ----
            if esfera_final != esfera_origem:  # "Não sei" sempre passa pela revisão do agente de destino
                rev = gerar_json(
                    _sistema_esfera(esfera_final),
                    [f"O Roteador encaminhou este caso para a sua secretaria. Motivo: {motivo}\n\n{pacote}\n\n"
                     "Você aceita a competência? Revise também a urgência."],
                    SCHEMA_REVISOR,
                )
                db.log(did, f"Agente {esfera_final}", "revisao_encaminhamento", rev)
                urgencia = rev["nivel_urgencia_revisado"]
                if not rev["aceita"]:
                    conflito = f"Agente de {esfera_final} recusou o encaminhamento: {rev['comentario']}"

        # ---- 4. Política de revisão humana ----
        motivos_humanos = []
        if urgencia == "CRÍTICO":
            motivos_humanos.append("urgência CRÍTICA")
        if confianca < CONFIANCA_MINIMA:
            motivos_humanos.append(f"confiança baixa ({confianca:.2f})")
        if conflito:
            motivos_humanos.append(conflito)
        if rec["inconsistencias"].strip():
            motivos_humanos.append(f"inconsistência no material: {rec['inconsistencias']}")
        status = "aguardando_gestor" if motivos_humanos else "encaminhada"

        db.atualizar_denuncia(
            did,
            status=status,
            esfera_final_roteada=esfera_final,
            houve_reroteamento=int(esfera_final != esfera_origem and not nao_sabe),
            motivo_roteamento=motivo,
            esferas_alerta=alertas,
            nivel_urgencia=urgencia,
            sintese_fatos=rec["sintese_fatos"],
            localizacao_identificada=rec["localizacao_identificada"],
            transcricao_audio=rec["transcricao_audio"],
            descricao_imagem=rec["descricao_imagem"],
            confianca=confianca,
            motivo_revisao_humana="; ".join(motivos_humanos) or None,
        )
        db.log(did, "Política de Governança", "pedido_revisao_humana" if motivos_humanos else "encaminhamento_automatico",
               {"status": status, "motivos": motivos_humanos, "esfera_final": esfera_final})
    except Exception as e:  # noqa: BLE001
        db.atualizar_denuncia(did, status="erro", motivo_revisao_humana=f"Falha na triagem automática: {e}")
        db.log(did, "Sistema", "erro_triagem", {"erro": str(e)})
    return db.obter_denuncia(did)
