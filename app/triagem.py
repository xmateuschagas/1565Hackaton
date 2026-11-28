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
import re
import subprocess

from google.genai import types

from . import db
from .llm import gerar_json
from .security_integrity import AVISO_INJECTION, isolar_relato, mascarar_pii

CONFIANCA_MINIMA = float(os.getenv("CONFIANCA_MINIMA", "0.6"))

COMPETENCIAS = {
    "Saúde (SMS)": "Clínicas da Família, UPAs e hospitais municipais, falta de médico ou remédio, vigilância sanitária, "
                   "focos de dengue, surtos, riscos sanitários a pessoas.",
    "Ordem Pública e Guarda Municipal (SEOP / GM-Rio)": "Desordem urbana, comércio ambulante irregular, ocupação de "
        "calçada, perturbação do sossego, vandalismo de bens públicos, apoio da Guarda Municipal. Crime em andamento "
        "também é avisado à polícia (190).",
    "Meio Ambiente e Limpeza Urbana (SMAC / Comlurb)": "Lixo acumulado, coleta, entulho, descarte irregular de "
        "resíduos (inclusive hospitalar), poluição de rios e córregos, poda e queda de árvores, maus-tratos a animais, "
        "queimadas.",
    "Conservação e Obras (SECONSERVA / SMO)": "Buracos em ruas, calçadas quebradas, bueiros e ralos entupidos, drenagem "
        "e alagamentos, pontes, muros públicos, obras paradas ou mal sinalizadas.",
    "Iluminação Pública (Rioluz)": "SOMENTE lâmpada de poste, praça, túnel ou viaduto apagada, queimada ou acesa de dia. "
        "Não inclui falta de luz em casas, queda de poste nem fio partido ou energizado (isso é da Light).",
    "Transportes e Trânsito (SMTR / CET-Rio)": "Ônibus, BRT, VLT, vans, ponto de ônibus, semáforo com defeito, "
        "sinalização de trânsito, engarrafamento, estacionamento irregular, faixa de pedestre.",
    "Educação (SME)": "Escolas e creches municipais: estrutura, merenda, falta de professor, segurança na porta da escola.",
    "Assistência Social (SMAS)": "Pessoa em situação de rua, criança ou idoso em vulnerabilidade, abandono, "
        "violência doméstica, acesso a programas sociais.",
    "Defesa Civil": "Risco de desabamento, deslizamento de encosta, rachaduras graves em imóvel, estrutura ameaçando cair.",
    "Concessionária / Serviço Externo": "Problemas atendidos por empresas ou órgãos fora da prefeitura: falta de energia "
        "em imóveis, queda de poste, fio partido ou energizado, transformador (Light); falta de água, vazamento de "
        "água ou esgoto da rede (Águas do Rio / Iguá / Rio+Saneamento); vazamento de gás encanado (Naturgy); "
        "emergência com risco imediato à vida ou crime em andamento (Bombeiros 193 / Polícia 190 / SAMU 192).",
}

# Catálogo fixo: o telefone e a orientação vêm do código, nunca da IA.
CONCESSIONARIAS = {
    "Light": {"telefone": "0800 021 0196 (WhatsApp: (21) 99981-6059)",
              "temas": "falta de luz, queda de poste, fio energizado ou partido, transformador"},
    "Águas do Rio": {"telefone": "0800 195 0 195 (na Barra e em Jacarepaguá, Iguá: 0800 400 0509; "
                                 "na Zona Oeste, Rio+Saneamento: 0800 772 1025)",
                     "temas": "falta de água, vazamento de água ou esgoto"},
    "Naturgy": {"telefone": "0800 024 0197", "temas": "vazamento de gás encanado"},
    "Defesa Civil": {"telefone": "199", "temas": "risco de desabamento, deslizamento ou queda de estrutura"},
    "Bombeiros / Emergência": {"telefone": "193 (Bombeiros) / 190 (Polícia) / 192 (SAMU)",
                               "temas": "risco imediato à vida, fio pegando fogo, crime em andamento"},
}
EXTERNOS = list(CONCESSIONARIAS)
RX_RISCO_ELETRICO = re.compile(r"fa[ií]sca|energizad|choque|pegando fogo|em chamas|fio\s+(solto|partido|ca[ií]do|"
                               r"arrebentado|no ch[aã]o)|poste\s+(ca[ií]d|caiu|tombad)|caiu\s+(um|o)\s+poste", re.I)


def orientacao_externa(nome: str, risco_eletrico: bool = False) -> str | None:
    """Texto de orientação ao cidadão montado a partir do catálogo fixo."""
    c = CONCESSIONARIAS.get(nome)
    if not c:
        return None
    texto = (f"Esse tipo de problema ({c['temas']}) é atendido diretamente por {nome}. "
             f"Para resolver mais rápido, acione agora: {c['telefone']}. "
             "Sua denúncia também ficou protocolada na ouvidoria para acompanhamento e fiscalização.")
    if risco_eletrico:
        texto += (" ATENÇÃO: com fio energizado ou poste caído, mantenha distância, não toque em nada e ligue já para "
                  "a Light (0800 021 0196) e para os Bombeiros (193). Se houver risco de desabamento, Defesa Civil (199).")
    return texto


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
        "encaminhamento_externo": {"type": "string", "enum": [""] + EXTERNOS,
                                   "description": "Empresa/órgão externo que atende diretamente o problema; '' se for da prefeitura."},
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
        "encaminhamento_externo": {"type": "string", "enum": [""] + EXTERNOS,
                                   "description": "'' quando for competência da prefeitura; senão o nome exato do catálogo."},
    },
    "required": ["esfera_final_roteada", "motivo_roteamento", "esferas_alerta", "confianca", "encaminhamento_externo"],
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
    esfera_origem = db.normalizar_esfera(d["esfera_informada_cidadao"])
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
        externo = rec.get("encaminhamento_externo") or ""

        # ---- 2. Roteador Semântico (só se o receptor recusou) ----
        if not rec["pertence_a_minha_esfera"]:
            rot = gerar_json(
                "Você é o Roteador Semântico da ouvidoria municipal. Decida qual secretaria tem competência "
                "PRIMÁRIA sobre o caso e quais devem ser alertadas. " + AVISO_INJECTION + "\n"
                "Se o problema é atendido por uma concessionária ou órgão externo, use a esfera "
                "'Concessionária / Serviço Externo' (ou 'Defesa Civil') e preencha encaminhamento_externo com um de: "
                + "; ".join(f"{k} ({v['temas']})" for k, v in CONCESSIONARIAS.items()) + ". "
                "Lâmpada de poste apagada é Rioluz (prefeitura), não Light.\n"
                + "\n".join(f"- {k}: {v}" for k, v in COMPETENCIAS.items()),
                [f"Esfera escolhida pelo cidadão: {esfera_origem}\n"
                 f"Parecer do agente de {esfera_origem}: {rec['justificativa']}\n\n{pacote}"],
                SCHEMA_ROTEADOR,
            )
            db.log(did, "Roteador Semântico", "reclassificacao", rot)
            esfera_final, motivo = rot["esfera_final_roteada"], rot["motivo_roteamento"]
            externo = rot.get("encaminhamento_externo") or externo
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

        # ---- encaminhamento externo: telefone e orientação vêm do catálogo, não da IA ----
        texto_todo = " ".join([d.get("relato_texto") or "", rec.get("transcricao_audio") or "",
                               rec.get("descricao_imagem") or "", rec.get("sintese_fatos") or ""])
        risco_eletrico = bool(RX_RISCO_ELETRICO.search(texto_todo))
        if externo not in CONCESSIONARIAS:
            externo = ""
        if risco_eletrico and externo in ("", "Bombeiros / Emergência") and esfera_final in (
                "Concessionária / Serviço Externo", "Iluminação Pública (Rioluz)"):
            externo = "Light"  # fio energizado/poste caído nunca é só lâmpada queimada
        if externo == "Light" and risco_eletrico:
            urgencia = "CRÍTICO"
            if esfera_final == "Iluminação Pública (Rioluz)":
                esfera_final = "Concessionária / Serviço Externo"
        orientacao = orientacao_externa(externo, risco_eletrico and externo == "Light") if externo else None
        if externo:
            db.log(did, "Catálogo de Serviços Externos", "orientacao_externa",
                   {"encaminhamento_externo": externo, "risco_eletrico": risco_eletrico})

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
            encaminhamento_externo=externo or None,
            orientacao_externa=orientacao,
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
