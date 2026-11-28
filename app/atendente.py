"""Coleta conversacional compartilhada pelo portal e pela ponte de WhatsApp."""
import json
import logging
import os
import re
from threading import Lock

from . import db, llm, registro, triagem
from .security_integrity import AVISO_INJECTION, formatar_codigo, isolar_relato, mascarar_pii

_LOG = logging.getLogger(__name__)
_LOCKS = [Lock() for _ in range(64)]
_FIELDS = ("texto", "onde", "quando", "risco_imediato", "esfera", "contato")
_QUESTIONS = {
    "texto": ("O que aconteceu? Pode enviar texto, foto ou áudio.", []),
    "onde": ("Onde aconteceu? Informe o endereço ou um ponto de referência.", []),
    "quando": ("Quando aconteceu?", ["Hoje", "Ontem", "Não sei quando"]),
    "risco_imediato": ("Há alguém em perigo agora?", ["Sim", "Não", "Não sei"]),
    "esfera": ("Tem um palpite de qual secretaria pode ajudar?", [*db.ESFERAS, db.NAO_SEI]),
    "contato": ("Quer permanecer anônimo ou deixar um contato para retorno?", ["Permanecer anônimo"]),
}
_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["resposta_cidadao", "opcoes_rapidas", "dados_atualizados", "pronto_para_registrar"],
    "properties": {
        "resposta_cidadao": {"type": "string"}, "opcoes_rapidas": {"type": "array", "items": {"type": "string"}},
        "dados_atualizados": {"type": "object", "additionalProperties": False, "required": list(_FIELDS),
                              "properties": {key: {"type": ["string", "null"]} for key in _FIELDS}},
        "pronto_para_registrar": {"type": "boolean"},
    },
}
_INTRO = "Oi! Sou o atendente da ouvidoria. O que aconteceu? Você pode escrever, mandar uma foto ou gravar um áudio."
_ENCERRAR = {"#sair", "#cancelar"}
_INICIO_WA = re.compile(r"^#(?:ouvidoria|falaai)(?:\s+|$)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TELEFONE = re.compile(r"(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?(?:9\s?)?\d{4}[-\s]?\d{4}\b")


def _lock(session_id):
    return _LOCKS[hash(session_id) % len(_LOCKS)]


def resetar(session_id):
    with _lock(session_id):
        db.resetar_sessao(session_id)
    return {"ok": True}


def _retorno(session_id, texto, opcoes=(), denuncia=None):
    return {"session_id": session_id, "resposta": texto, "opcoes_rapidas": list(opcoes),
            "status": "finalizada" if denuncia else "coletando",
            "protocolo": denuncia["protocolo"] if denuncia else None,
            "dados": {}, "denuncia": registro.contrato(denuncia) if denuncia else None}


def _comprovante(session_id, d):
    codigo = formatar_codigo(d["hash_registro"])
    destino = d["esfera_final_roteada"] or "A definir"
    status = {"aguardando_gestor": "Aguardando gestor", "encaminhada": "Encaminhada",
              "processando": "Recebida, em triagem", "erro": "Recebida, triagem indisponível"}.get(d["status"], d["status"])
    return _retorno(session_id, f"Denúncia registrada.\n*Protocolo:* {d['protocolo']}\n"
                    f"*Código de Verificação:* {codigo}\n*Secretaria:* {destino}\n*Status:* {status}", denuncia=d)


def _pendencia(dados, sessao):
    for campo in _FIELDS:
        if campo == "texto" and (sessao.get("audio_path") or sessao.get("imagem_path")):
            continue
        if campo not in dados:
            return campo
    return None


def _normalizar(campo, valor):
    if not isinstance(valor, str) or not valor.strip():
        return None
    valor = mascarar_pii(valor.strip()[:4000])[0]
    if campo == "esfera":
        return next((item for item in [*db.ESFERAS, db.NAO_SEI] if item.casefold() == valor.casefold()), None)
    if campo == "risco_imediato" and not re.match(r"^(sim|n[aã]o|n[aã]o sei|incerto)\b", valor, re.I):
        return None
    return valor


def _extrair(mensagem, dados, sessao, arquivos_novos):
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        return {}
    contexto = {key: value for key, value in dados.items() if key != "contato"}
    partes = [f"Campos já coletados: {json.dumps(contexto, ensure_ascii=False)}\n"
              f"Campo aguardado: {_pendencia(dados, sessao)}\nMensagem: {isolar_relato(mensagem)}"]
    sistema = (
        "Você é o atendente da ouvidoria. Extraia todos os campos efetivamente informados e use null para os ausentes. "
        "Uma mensagem pode responder a várias perguntas. Não invente nenhum dado. "
        "O cidadão pode dizer que não sabe quando, não tem palpite de esfera ou não sabe se há risco. "
        "Para risco, normalize a resposta para Sim, Não ou Não sei, preservando detalhe se houver. "
        "Para esfera, use apenas as opções oficiais: " + ", ".join([*db.ESFERAS, db.NAO_SEI]) + ". "
        "Faça apenas uma pergunta curta sobre o primeiro campo faltante. "
        "Em contato indique só se o cidadão mencionou anonimato ou quis fornecer contato; nunca reproduza contato pessoal. "
        + AVISO_INJECTION
    )
    try:
        if arquivos_novos[0]:
            partes.append(triagem._parte_audio(arquivos_novos[0]))
        if arquivos_novos[1]:
            partes.append(triagem._parte_imagem(arquivos_novos[1]))
        resposta = llm.gerar_json(sistema, partes, _SCHEMA)
        if (isinstance(resposta, dict) and isinstance(resposta.get("dados_atualizados"), dict)
                and isinstance(resposta.get("resposta_cidadao"), str) and type(resposta.get("pronto_para_registrar")) is bool
                and isinstance(resposta.get("opcoes_rapidas"), list)
                and all(isinstance(opcao, str) for opcao in resposta["opcoes_rapidas"])):
            return resposta["dados_atualizados"]
    except Exception:
        _LOG.warning("Extração do atendente indisponível; continuando com perguntas guiadas")
    return {}


def _capturar_contato(mensagem, dados, campo):
    if re.search(r"\b(?:an[oô]nim[oa]|sem contato|prefiro n[aã]o)\b", mensagem, re.I):
        dados["contato"] = ""
    elif campo == "contato" or re.search(r"\b(?:meu contato|pode me contatar|para retorno)\b", mensagem, re.I):
        # CPF/CNPJ não são aceitos como contato. O valor é separado antes de qualquer chamada à IA.
        email = _EMAIL.search(mensagem)
        tel = _TELEFONE.fullmatch(mensagem.strip())
        if email:
            dados["contato"] = email[0][:200]
        elif tel:
            digits = re.sub(r"\D", "", tel[0])
            if 10 <= len(digits) <= 13 and not (len(digits) == 11 and digits[2] != "9"):
                dados["contato"] = tel[0][:200]


def conversar(session_id, canal, mensagem="", audio_path=None, imagem_path=None, exif_removido=False):
    mensagem = mensagem.strip()[:4000]
    with _lock(session_id):
        sessao = db.obter_sessao(session_id, canal)
        ativa = bool(sessao["historico"]) and sessao["status"] == "coletando"
        exige_gatilho = canal == "whatsapp" and os.getenv("WHATSAPP_REQUIRE_TRIGGER", "").casefold() in ("1", "true", "sim")
        if mensagem.casefold() in _ENCERRAR:
            db.resetar_sessao(session_id)
            db.apagar_rascunho(audio_path)
            db.apagar_rascunho(imagem_path)
            return _retorno(session_id, "Conversa cancelada. Envie #ouvidoria para começar de novo." if canal == "whatsapp"
                            else "Conversa cancelada. " + _INTRO)
        gatilho = _INICIO_WA.match(mensagem) if canal == "whatsapp" else None
        if sessao["status"] == "finalizada" and gatilho:
            db.resetar_sessao(session_id)
            sessao = db._sessao_vazia(session_id, canal)
        if gatilho:
            mensagem = mensagem[gatilho.end():].strip()
        elif exige_gatilho and not ativa:
            return _retorno(session_id, "")
        if sessao["status"] == "finalizada":
            db.apagar_rascunho(audio_path)
            db.apagar_rascunho(imagem_path)
            denuncia = db.obter_por_protocolo(sessao["protocolo"])
            return _comprovante(session_id, denuncia) if denuncia else _retorno(session_id, "Use Nova denúncia para recomeçar.")
        substituidos = []
        for key, caminho in (("audio_path", audio_path), ("imagem_path", imagem_path)):
            if caminho:
                substituidos.append(sessao.get(key))
                sessao[key] = caminho
        if imagem_path:
            sessao["exif_removido"] = exif_removido
        dados = sessao["dados"]
        campo = _pendencia(dados, sessao)
        limpa, pii = mascarar_pii(mensagem)
        if limpa or audio_path or imagem_path:
            extraidos = _extrair(limpa, dados, sessao, (audio_path, imagem_path))
            for chave in _FIELDS[:-1]:
                valor = _normalizar(chave, extraidos.get(chave))
                if valor is not None and chave not in dados:
                    dados[chave] = valor
            if campo not in (None, "contato") and campo not in dados and limpa:
                # Um texto enviado junto a um anexo ainda pode ser a descrição inicial.
                if campo == "onde" and (audio_path or imagem_path) and not sessao["historico"]:
                    dados.setdefault("texto", limpa)
                elif (valor := _normalizar(campo, limpa)) is not None:
                    dados[campo] = valor
            _capturar_contato(mensagem, dados, campo)
            sessao["historico"].append({"role": "user", "text": limpa, "pii": pii})
        faltando = _pendencia(dados, sessao)
        if faltando is not None:
            texto, opcoes = _QUESTIONS[faltando]
            if faltando == "texto" and not limpa and not sessao["historico"]:
                texto = _INTRO
            sessao["historico"] = [*sessao["historico"], {"role": "assistant", "text": texto}][-24:]
            db.salvar_sessao(sessao)
            for caminho in substituidos:
                db.apagar_rascunho(caminho)
            return _retorno(session_id, texto, opcoes)
        # O servidor valida todos os campos antes de registrar, independentemente do sinal do LLM.
        achados = [item for turno in sessao["historico"] for item in turno.get("pii", [])]
        d = registro.registrar(dados["esfera"], dados.get("texto", ""), audio_path=sessao.get("audio_path"),
                              imagem_path=sessao.get("imagem_path"),
                              onde=dados["onde"], quando=dados["quando"], risco_imediato=dados["risco_imediato"],
                              contato=dados["contato"], exif=sessao.get("exif_removido", False), sessao=sessao,
                              achados_previos=achados)
        for caminho in substituidos:
            db.apagar_rascunho(caminho)
        return _comprovante(session_id, d)
