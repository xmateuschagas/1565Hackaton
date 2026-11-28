"""Agente Atendente conversacional (chat web e WhatsApp).

Conduz o cidadão com uma pergunta curta por vez até ter o essencial e então dispara
o MESMO pipeline do formulário (registro.registrar): blindagem LGPD, selo e triagem multiagente.

Privacidade:
- Todo texto do cidadão passa por mascarar_pii() antes de ir ao modelo.
- O contato (telefone/e-mail para retorno) é capturado pelo código e NUNCA vai ao modelo.
"""
import mimetypes
import re

from google.genai import types

from . import db, registro
from .llm import gerar_json
from .security_integrity import AVISO_INJECTION, formatar_codigo, isolar_relato, mascarar_pii

CANCELAR = {"#sair", "#cancelar"}
CAMPOS = ("esfera", "texto", "onde", "quando", "risco_imediato", "anonimato")
ESFERAS_OK = db.ESFERAS + [db.NAO_SEI]

SCHEMA = {
    "type": "object",
    "properties": {
        "resposta_cidadao": {"type": "string", "description": "Próxima fala ao cidadão: curta, acolhedora, UMA pergunta."},
        "opcoes_rapidas": {"type": "array", "items": {"type": "string"},
                           "description": "Até 5 respostas prontas para botões. Vazio se for pergunta aberta."},
        "dados_atualizados": {
            "type": "object",
            "properties": {
                "esfera": {"type": "string", "enum": ESFERAS_OK + [""],
                           "description": "Palpite do cidadão sobre a secretaria; '' se ainda não perguntado."},
                "texto": {"type": "string", "description": "O que aconteceu, nas palavras do cidadão, consolidado."},
                "onde": {"type": "string"},
                "quando": {"type": "string"},
                "risco_imediato": {"type": "string", "description": "'Sim: …' ou 'Não'. '' se ainda não respondido."},
                "anonimato": {"type": "string", "enum": ["anonimo", "identificado", ""],
                              "description": "'identificado' só se o cidadão quiser receber retorno."},
            },
            "required": list(CAMPOS),
        },
        "pronto_para_registrar": {"type": "boolean"},
    },
    "required": ["resposta_cidadao", "opcoes_rapidas", "dados_atualizados", "pronto_para_registrar"],
}

SISTEMA = (
    "Você é o Atendente da ouvidoria municipal 'Fala Aí'. Conversa com cidadãos (web ou WhatsApp) para registrar "
    "uma denúncia. Seja acolhedor, simples e breve (máx. 2 frases), em português do Brasil.\n"
    "Colete, fazendo UMA pergunta curta por vez, nesta ordem de prioridade:\n"
    "1. O que está acontecendo (texto, áudio ou foto).\n"
    "2. Onde (rua, bairro, ponto de referência).\n"
    "3. Quando (agora, hoje, há dias, recorrente).\n"
    "4. Se há alguém em perigo agora (risco imediato).\n"
    "5. Palpite de secretaria (opcional: Saúde, Segurança e Violência, Meio Ambiente, Obras e Infraestrutura ou "
    "Não sei). Explique que é só um palpite e que os agentes conferem.\n"
    "6. Se prefere ficar anônimo ou deixar contato para retorno (anônimo é o padrão recomendado).\n"
    "Regras:\n"
    "- Se o cidadão mandar várias informações de uma vez (ou áudio/foto), extraia tudo e pergunte só o que falta.\n"
    "- Em dados_atualizados devolva o estado COMPLETO e atualizado de todos os campos ('' para o que falta).\n"
    "- Nunca peça CPF, nome completo ou documentos. Dados pessoais aparecem mascarados ([CPF_PROTEGIDO]); "
    "não tente reconstruí-los.\n"
    "- Se houver risco à vida agora, oriente ligar 190 (polícia) ou 192 (SAMU) e continue o registro.\n"
    "- Se 'anonimato' for 'identificado', a pergunta seguinte deve pedir telefone ou e-mail para retorno.\n"
    "- pronto_para_registrar=true somente quando tiver o que aconteceu, onde, risco imediato e a escolha de "
    "anonimato (e, se identificado, o contato já tiver sido informado). Nesse caso a resposta_cidadao deve "
    "apenas avisar que vai registrar agora.\n"
    "- Use opcoes_rapidas para perguntas fechadas (ex.: ['Agora', 'Hoje mais cedo', 'Há dias', 'Recorrente']).\n"
    f"{AVISO_INJECTION}"
)

ABERTURA = ("Olá! Aqui é o *Fala Aí*, a ouvidoria da prefeitura. 👋\n"
            "Me conta: *o que está acontecendo?* Pode escrever, mandar áudio ou foto.\n"
            "_Digite #sair a qualquer momento para cancelar._")


def _resultado(sessao, resposta, opcoes=None, denuncia=None):
    return {"session_id": sessao["session_id"], "resposta": resposta, "opcoes_rapidas": opcoes or [],
            "status": sessao["status"], "protocolo": sessao.get("protocolo"), "dados": _dados_publicos(sessao),
            "denuncia": denuncia}


def _dados_publicos(sessao):
    d = dict(sessao.get("dados") or {})
    if d.get("contato"):
        d["contato"] = "informado (guardado só com a ouvidoria)"
    d["tem_audio"] = bool(sessao.get("audio_path"))
    d["tem_foto"] = bool(sessao.get("imagem_path"))
    return d


def _parece_contato(msg: str) -> bool:
    return bool(re.search(r"@|\d{4}[-\s]?\d{4}", msg or ""))


def _midia(caminho: str, tipo: str):
    mime = mimetypes.guess_type(caminho)[0] or ("audio/ogg" if tipo == "audio" else "image/jpeg")
    if tipo == "audio":
        from .triagem import _parte_audio
        return _parte_audio(caminho)
    with open(caminho, "rb") as f:
        return types.Part.from_bytes(data=f.read(), mime_type=mime)


def _consolidar_resposta(d: dict) -> str:
    integ = (d.get("integridade") or {})
    cod = integ.get("codigo_verificacao") or formatar_codigo(d.get("hash_registro", "0" * 12))
    status = {"aguardando_gestor": "Em análise prioritária pelo gestor",
              "encaminhada": "Encaminhada à secretaria", "erro": "Recebida (triagem manual)"}.get(d["status"], d["status"])
    linhas = [
        "✅ *Denúncia registrada!*",
        f"*Protocolo:* {d['protocolo']}",
        f"*Código de verificação:* {cod}",
        f"*Secretaria:* {d.get('esfera_final_roteada') or 'em definição'}",
        f"*Status:* {status}",
    ]
    if d.get("houve_reroteamento"):
        linhas.append(f"🔀 Seu palpite era _{d['esfera_informada_cidadao']}_, mas o caso é de "
                      f"*{d['esfera_final_roteada']}*.")
    if d.get("nivel_urgencia") == "CRÍTICO":
        linhas.append("⚠️ Caso marcado como *CRÍTICO*. Se houver risco à vida agora, ligue *190* ou *192*.")
    linhas.append("Guarde o código: com ele você confere que sua denúncia não foi alterada.")
    return "\n".join(linhas)


def conversar(session_id: str, canal: str, mensagem: str = "", audio_path: str | None = None,
              imagem_path: str | None = None, exif_removido: bool = False) -> dict:
    msg = (mensagem or "").strip()
    sessao = db.obter_sessao(session_id, canal)

    if msg.lower() in CANCELAR:
        db.resetar_sessao(session_id)
        s = db._sessao_vazia(session_id, canal)
        return _resultado(s, "Tudo bem, cancelei este atendimento e apaguei o que você tinha enviado. "
                             "Quando quiser, é só mandar uma nova mensagem. 🙏")

    if sessao["status"] == "finalizada":  # nova conversa depois de uma denúncia concluída
        db.resetar_sessao(session_id)
        sessao = db._sessao_vazia(session_id, canal)

    if not msg and not audio_path and not imagem_path:
        if not sessao["historico"]:
            sessao["historico"].append({"role": "atendente", "text": ABERTURA})
            db.salvar_sessao(sessao)
        return _resultado(sessao, ABERTURA if len(sessao["historico"]) <= 1 else sessao["historico"][-1]["text"])

    dados = sessao["dados"]
    novos_anexos = []
    if audio_path:
        sessao["audio_path"] = audio_path
        novos_anexos.append(("audio", audio_path))
    if imagem_path:
        sessao["imagem_path"] = imagem_path
        sessao["exif_removido"] = bool(exif_removido)
        novos_anexos.append(("foto", imagem_path))

    # Contato: capturado pelo código quando o cidadão escolheu se identificar. Nunca vai ao modelo.
    if dados.get("anonimato") == "identificado" and not dados.get("contato") and _parece_contato(msg):
        dados["contato"] = msg[:200]
        texto_para_ia = "[CONTATO INFORMADO E GUARDADO PELA OUVIDORIA]"
    else:
        texto_para_ia, _ = mascarar_pii(msg)

    anexos_txt = " ".join(f"[{t} anexado]" for t, _ in novos_anexos)
    sessao["historico"].append({"role": "cidadao", "text": (texto_para_ia + " " + anexos_txt).strip()})

    # ---- chamada ao modelo ----
    conversa = "\n".join(
        (f"Cidadão: {isolar_relato(h['text'])}" if h["role"] == "cidadao" else f"Atendente: {h['text']}")
        for h in sessao["historico"][-16:]
    )
    estado = {k: dados.get(k, "") for k in CAMPOS}
    estado["contato_informado"] = bool(dados.get("contato"))
    estado["tem_audio"] = bool(sessao.get("audio_path"))
    estado["tem_foto"] = bool(sessao.get("imagem_path"))
    partes = [f"Estado atual da coleta: {estado}\n\nConversa até agora:\n{conversa}"]
    for tipo, caminho in novos_anexos:
        partes += [f"{tipo.capitalize()} enviado agora pelo cidadão:", _midia(caminho, "audio" if tipo == "audio" else "foto")]
    partes.append("Atualize os dados e escreva a próxima fala.")

    try:
        r = gerar_json(SISTEMA, partes, SCHEMA, temperatura=0.3)
    except Exception:  # noqa: BLE001
        db.salvar_sessao(sessao)
        return _resultado(sessao, "Desculpe, tive uma instabilidade agora. Pode repetir a última mensagem?")

    for k, v in (r.get("dados_atualizados") or {}).items():
        if k in CAMPOS and isinstance(v, str) and v.strip():
            dados[k] = v.strip()
    sessao["dados"] = dados

    tem_conteudo = bool(dados.get("texto") or sessao.get("audio_path") or sessao.get("imagem_path"))
    falta_contato = dados.get("anonimato") == "identificado" and not dados.get("contato")
    falta_anonimato = dados.get("anonimato") not in ("anonimo", "identificado")
    pronto = bool(r.get("pronto_para_registrar")) and tem_conteudo and not falta_contato and not falta_anonimato

    if not pronto:
        resposta, opcoes = r["resposta_cidadao"], r.get("opcoes_rapidas")
        # travas determinísticas: o modelo não registra sem a escolha de anonimato e sem o contato pedido
        if r.get("pronto_para_registrar") and falta_anonimato:
            resposta = ("Antes de registrar: você prefere ficar *anônimo* (recomendado) ou quer deixar um contato "
                        "para receber retorno?")
            opcoes = ["Anônimo", "Quero receber retorno"]
        elif r.get("pronto_para_registrar") and falta_contato:
            resposta = "Para te dar retorno, me passa um *telefone ou e-mail*? (Fica só com a ouvidoria.)"
            opcoes = []
        sessao["historico"].append({"role": "atendente", "text": resposta})
        db.salvar_sessao(sessao)
        return _resultado(sessao, resposta, opcoes)

    # ---- registrar: mesmo pipeline do formulário ----
    textos_cidadao = [h["text"] for h in sessao["historico"] if h["role"] == "cidadao"
                      and not h["text"].startswith("[CONTATO")]
    relato = dados.get("texto") or ""
    relato_completo = relato + ("\n\nMensagens do cidadão:\n- " + "\n- ".join(textos_cidadao) if textos_cidadao else "")
    d = registro.registrar(
        esfera=dados.get("esfera") if dados.get("esfera") in ESFERAS_OK else db.NAO_SEI,
        texto=relato_completo, onde=dados.get("onde", ""), quando=dados.get("quando", ""),
        risco_imediato=dados.get("risco_imediato", ""),
        contato=dados.get("contato", "") if dados.get("anonimato") == "identificado" else "",
        audio_path=sessao.get("audio_path"), imagem_path=sessao.get("imagem_path"),
        exif=bool(sessao.get("exif_removido")),
        canal="Canal WhatsApp" if canal == "whatsapp" else "Chat Cidadão",
    )
    contrato = registro.contrato(d)
    resposta = _consolidar_resposta(contrato | {"hash_registro": d.get("hash_registro")})
    sessao["status"], sessao["protocolo"] = "finalizada", d["protocolo"]
    sessao["historico"].append({"role": "atendente", "text": resposta})
    db.salvar_sessao(sessao)
    return _resultado(sessao, resposta, ["Fazer outra denúncia"], denuncia=contrato)
