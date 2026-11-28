"""Envio do protocolo e do resumo por e-mail ao cidadão identificado (smtplib, sem dependências extras)."""
import os
import smtplib
import ssl
import threading
from email.message import EmailMessage

from . import db

URL_PUBLICA = os.getenv("URL_PUBLICA", "https://falaai.microtecon.com.br")


def configurado() -> bool:
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"))


def _corpo(d: dict) -> tuple[str, str]:
    i = d.get("integridade") or {}
    linhas = [
        ("Protocolo", d.get("protocolo")),
        ("Código de verificação", i.get("codigo_verificacao")),
        ("Secretaria responsável", d.get("esfera_final_roteada") or "em definição"),
        ("Situação", {"aguardando_gestor": "em análise prioritária pelo gestor",
                      "encaminhada": "encaminhada à secretaria"}.get(d.get("status"), d.get("status"))),
        ("Urgência", d.get("nivel_urgencia")),
        ("O que foi relatado", d.get("sintese_fatos")),
        ("Endereço", d.get("onde") or d.get("localizacao_identificada")),
        ("Quando", d.get("quando")),
        ("Atendimento direto", d.get("orientacao_externa")),
    ]
    texto = "Olá! Sua denúncia foi registrada na ouvidoria Fala Aí.\n\n" + "\n".join(
        f"{k}: {v}" for k, v in linhas if v) + (
        f"\n\nPara consultar, acesse {URL_PUBLICA} e toque em 'Consultar protocolo'.\n"
        "Com o código de verificação você confere que a denúncia não foi alterada.\n\n"
        "Não responda este e-mail. Fala Aí · Ouvidoria Inteligente")
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    html = (
        "<div style='font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#14213d'>"
        "<div style='background:#081326;color:#fff;padding:16px 20px;border-radius:10px 10px 0 0'>"
        "<b style='font-size:18px'>Fala Aí · Ouvidoria Inteligente</b></div>"
        "<div style='border:1px solid #dde3ea;border-top:0;padding:20px;border-radius:0 0 10px 10px'>"
        "<p>Olá! Sua denúncia foi registrada.</p><table style='border-collapse:collapse;width:100%'>"
        + "".join(f"<tr><td style='padding:6px 8px;color:#5b6778;white-space:nowrap;vertical-align:top'>{esc(k)}</td>"
                  f"<td style='padding:6px 8px'><b>{esc(v)}</b></td></tr>" for k, v in linhas if v)
        + f"</table><p style='margin-top:16px'><a href='{URL_PUBLICA}' style='background:#0f766e;color:#fff;"
        "padding:10px 16px;border-radius:8px;text-decoration:none'>Consultar protocolo</a></p>"
        "<p style='color:#5b6778;font-size:12px'>Com o código de verificação você confere que a denúncia não foi "
        "alterada. Não responda este e-mail.</p></div></div>")
    return texto, html


def enviar_resumo(email: str, d: dict, did: int):
    if not configurado():
        db.log(did, "Notificação", "email_nao_configurado", {"destino": "cidadão identificado"})
        return
    msg = EmailMessage()
    msg["Subject"] = f"Fala Aí · Protocolo {d.get('protocolo')}"
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    msg["To"] = email
    texto, html = _corpo(d)
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    try:
        porta = int(os.getenv("SMTP_PORT", "587"))
        if porta == 465:
            srv = smtplib.SMTP_SSL(os.environ["SMTP_HOST"], porta, context=ssl.create_default_context(), timeout=20)
        else:
            srv = smtplib.SMTP(os.environ["SMTP_HOST"], porta, timeout=20)
            srv.starttls(context=ssl.create_default_context())
        with srv:
            srv.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
            srv.send_message(msg)
        db.log(did, "Notificação", "email_enviado", {"protocolo": d.get("protocolo")})
    except Exception as e:  # noqa: BLE001
        db.log(did, "Notificação", "email_falhou", {"erro": str(e)[:300]})


def enviar_resumo_async(email: str, d: dict, did: int):
    threading.Thread(target=enviar_resumo, args=(email, d, did), daemon=True).start()
