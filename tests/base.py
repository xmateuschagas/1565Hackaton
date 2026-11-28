"""Ambiente isolado para os testes: banco temporário e sem chamadas de rede ao modelo."""
import os
import shutil
import tempfile
import unittest

_TMP = tempfile.mkdtemp(prefix="falaai-testes-")
os.environ.setdefault("PREFEITURA_HMAC_SECRET", "segredo-de-teste")
os.environ["DB_PATH"] = os.path.join(_TMP, "teste.db")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")
os.environ.pop("WAHA_API_KEY", None)          # nenhum envio real de WhatsApp
for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
    os.environ.pop(k, None)                   # nenhum envio real de e-mail

from app import db  # noqa: E402


class BancoLimpo(unittest.TestCase):
    """Cada teste começa com um banco vazio."""

    def setUp(self):
        if os.path.exists(db.DB_PATH):
            os.remove(db.DB_PATH)
        shutil.rmtree(db.UPLOAD_DIR, ignore_errors=True)
        db.init()
