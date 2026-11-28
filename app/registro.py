"""Pipeline único de registro de denúncia.

Usado tanto pelo formulário (POST /api/denuncias) quanto pelo atendente conversacional
(chat web e WhatsApp), para que a blindagem, o selo e a triagem sejam sempre os mesmos.
"""
import os
import uuid

from . import db, triagem
from .security_integrity import formatar_codigo, mascarar_pii, remover_exif

MAX_BYTES = 15 * 1024 * 1024


def salvar_bytes(dados: bytes, prefixo: str, ext: str, *, exigir_foto_sanitizada=False) -> tuple[str, bool]:
    """Grava um anexo no diretório de uploads. Fotos passam pela remoção de EXIF."""
    if len(dados) > MAX_BYTES:
        raise ValueError("Arquivo maior que 15 MB")
    ext = (ext or "").lower()[:6] or (".webm" if prefixo == "audio" else ".jpg")
    if not ext.startswith("."):
        ext = "." + ext
    exif = False
    if prefixo == "imagem":
        limpo, exif = remover_exif(dados)
        if limpo is dados and exigir_foto_sanitizada:
            raise ValueError("A foto não pôde ser sanitizada. Escolha um JPEG, PNG ou WebP válido.")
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
        "risco_imediato", "pii_mascarada", "exif_removido")}
    out["timestamp_utc"] = d.get("criado_em")
    out["relato_sanitizado_lgpd"] = d.get("relato_texto")
    out["identificado"] = bool(d.get("contato"))
    out["exif_removido"] = bool(d.get("exif_removido"))
    if verificar:
        out["integridade"] = db.verificar_integridade_registro(d)
    return out


def registrar(esfera: str, texto: str = "", onde: str = "", quando: str = "", risco_imediato: str = "",
              contato: str = "", audio_path: str | None = None, imagem_path: str | None = None,
              exif: bool = False, canal: str = "Portal Cidadão", *, sessao=None, achados_previos=()) -> dict:
    """Sanitiza, sela, registra e dispara a triagem multiagente. Bloqueante (chamar em threadpool)."""
    if esfera not in db.ESFERAS + [db.NAO_SEI]:
        esfera = db.NAO_SEI
    # Blindagem LGPD: nada com CPF/telefone/e-mail/placa é gravado no relato nem enviado à IA
    achados, limpos = list(achados_previos), {}
    for k, v in (("texto", texto), ("onde", onde), ("quando", quando), ("risco_imediato", risco_imediato)):
        limpos[k], a = mascarar_pii((v or "").strip()[:4000])
        achados += [f"{k}: {x}" for x in a]
    contato = (contato or "").strip()[:200]
    d = db.criar_denuncia(esfera, limpos["texto"], audio_path, imagem_path,
                          onde=limpos["onde"], quando=limpos["quando"], risco_imediato=limpos["risco_imediato"],
                          contato=contato or None, pii_mascarada=achados, exif_removido=int(exif), sessao_chat=sessao)
    db.log(d["id"], canal, "denuncia_recebida",
           {"esfera_informada": esfera, "anonima": not contato, "tem_audio": bool(audio_path),
            "tem_foto": bool(imagem_path)})
    db.log(d["id"], "Blindagem LGPD", "sanitizacao",
           {"pii_mascarada": achados, "exif_removido": exif, "relato_isolado_em_tags": True})
    db.log(d["id"], "Selo de Integridade", "registro_selado",
           {"hash_anterior": d["hash_anterior"], "hash_registro": d["hash_registro"],
            "codigo_verificacao": formatar_codigo(d["hash_registro"])})
    return triagem.processar(d["id"])
