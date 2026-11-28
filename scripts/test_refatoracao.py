"""Validação em SQLite temporário, com o provedor Gemini substituído por respostas sintéticas."""
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db, llm, main, security_integrity, triagem


class RefatoracaoTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_PATH", str(Path(temp) / "test.db")))
        self.enterContext(patch.object(db, "UPLOAD_DIR", str(Path(temp) / "uploads")))
        self.enterContext(patch.object(security_integrity, "SEGREDO", b"chave-exclusiva-do-teste"))
        self.enterContext(patch.dict(os.environ, {"GESTOR_USER": "admin", "GESTOR_PASS": "senha-do-teste",
                          "WHATSAPP_WEBHOOK_SECRET": "segredo-do-teste", "WHATSAPP_REQUIRE_TRIGGER": "true",
                          "WHATSAPP_ALLOWED_SENDERS": "5521999999999", "GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}))
        self.enterContext(patch.object(triagem, "processar", self.triagem_fixture))
        self.client = self.enterContext(TestClient(main.app))

    @staticmethod
    def triagem_fixture(did):
        db.atualizar_denuncia(did, status="aguardando_gestor", esfera_final_roteada=db.ESFERAS[-1])
        return db.obter_denuncia(did)

    def test_rotas_e_compatibilidade(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        for path in ("/api/denuncias", "/api/planos", "/api/perfil", "/api/auditoria"):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.post("/api/chat", json={"mensagem": "teste"}).status_code, 405)
        self.assertEqual(self.client.get("/api/inexistente").status_code, 404)
        login = self.client.post("/api/auth/login", json={"usuario": "admin", "senha": "senha-do-teste"})
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        self.assertEqual(self.client.get("/api/perfil", headers=headers).status_code, 200)
        with patch.object(security_integrity.time, "time", return_value=security_integrity.time.time() + 43200):
            self.assertIsNone(security_integrity.validar_token_gestor(token))
        direct = self.client.post("/api/denuncias", data={"esfera": db.ESFERAS[0], "texto": "CPF 123.456.789-09"})
        self.assertEqual(direct.status_code, 200)
        d = direct.json()
        self.assertIn("[CPF_PROTEGIDO]", d["relato_sanitizado_lgpd"])
        self.assertEqual(d["integridade"]["status_auditoria"], "INTEGRO")
        path = "/api/denuncias/" + d["protocolo"]
        self.assertNotIn("trilha", self.client.get(path).json())
        self.assertIn("trilha", self.client.get(path, headers=headers).json())
        self.assertEqual(self.client.get(path + "/midia/foto?token=" + token).status_code, 401)
        verificar = self.client.get("/api/verificar/" + d["integridade"]["codigo_verificacao"])
        self.assertEqual(verificar.json()["protocolo"], d["protocolo"])

    def test_chat_fluxo_completo_e_expiracao(self):
        sid = str(uuid.uuid4())

        def responder(texto):
            resposta = self.client.post("/api/cidadao/chat", data={"session_id": sid, "mensagem": texto})
            self.assertEqual(resposta.status_code, 200)
            return resposta.json()

        campos = {"texto": "Buraco na pista", "onde": "Rua do Catete", "quando": "Hoje",
                  "risco_imediato": "Não", "esfera": db.NAO_SEI, "contato": None}
        retorno = {"resposta_cidadao": "Prefere ficar anônimo?", "opcoes_rapidas": [],
                   "dados_atualizados": campos, "pronto_para_registrar": False}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "mock"}), patch.object(llm, "gerar_json", return_value=retorno) as guia:
            r = responder("Buraco no Catete hoje, sem risco, não sei a secretaria. Meu CPF é 123.456.789-09")
            self.assertIn("anônimo", r["resposta"])
        self.assertIn("[CPF_PROTEGIDO]", guia.call_args.args[1][0])
        self.assertNotIn("123.456.789-09", guia.call_args.args[1][0])
        r = responder("Permanecer anônimo")
        self.assertEqual(r["status"], "finalizada")
        self.assertEqual(responder("Permanecer anônimo")["protocolo"], r["protocolo"])
        self.assertEqual(len(db.listar_denuncias()), 1)
        self.assertEqual(self.client.post("/api/cidadao/chat/reset", json={"session_id": sid}).status_code, 200)
        responder("Buraco na pista")
        with db.conn() as c:
            c.execute("UPDATE sessoes_chat SET atualizado_em=? WHERE session_id=?", (db.desde(1), "web:" + sid))
        responder("Outro relato")
        self.assertEqual(db.obter_sessao("web:" + sid)["dados"], {"texto": "Outro relato"})
        self.assertIn("cancelada", responder("#CANCELAR")["resposta"])

    def test_whatsapp_opt_in_e_isolamento(self):
        path = "/api/webhooks/whatsapp"
        headers = {"X-Webhook-Secret": "segredo-do-teste"}

        def enviar(remetente, text, auth=None):
            return self.client.post(path, json={"from": remetente, "text": text}, headers=auth or {})

        numero = "5521999999999"
        self.assertEqual(enviar(numero, "#falaai").status_code, 401)
        for remetente in ("1122@g.us", "status@broadcast", "5521888888888"):
            self.assertEqual(enviar(remetente, "#falaai", headers).json()["reply"], "")
        self.assertEqual(enviar(numero, "Mensagem pessoal", headers).json()["reply"], "")
        self.assertIn("aconteceu", enviar(numero + "@s.whatsapp.net", "#falaai", headers).json()["reply"])
        self.assertIn("Onde", enviar(numero, "Buraco na rua", headers).json()["reply"])
        self.assertIn("cancelada", enviar(numero, "#sair", headers).json()["reply"])
        self.assertFalse(db.obter_sessao("wa:" + numero, "whatsapp")["historico"])

    def test_spa(self):
        if not (main.STATIC / "index.html").is_file():
            self.skipTest("Compile e copie o frontend para app/static antes deste teste.")
        response = self.client.get("/painel")
        self.assertEqual(response.status_code, 200)
        assets = list((main.STATIC / "assets").glob("*.js"))
        self.assertTrue(assets)
        self.assertEqual(self.client.get("/assets/" + assets[0].name).status_code, 200)
