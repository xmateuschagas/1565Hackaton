import sqlite3
import unittest

from tests.base import BancoLimpo
from app import db


class SeloDeIntegridade(BancoLimpo):
    def _tres_denuncias(self):
        return [db.criar_denuncia("Saúde", f"relato {i}", None, None, onde=f"Rua {i}") for i in range(3)]

    def test_registros_novos_sao_integros_e_encadeados(self):
        a, b, c = self._tres_denuncias()
        self.assertEqual(b["hash_anterior"], a["hash_registro"])
        self.assertEqual(c["hash_anterior"], b["hash_registro"])
        for d in (a, b, c):
            self.assertEqual(db.verificar_integridade_registro(db.obter_denuncia(d["id"]))["status_auditoria"], "INTEGRO")

    def test_alterar_relato_no_banco_e_detectado(self):
        a, _, _ = self._tres_denuncias()
        con = sqlite3.connect(db.DB_PATH)
        con.execute("UPDATE denuncias SET relato_texto='adulterado' WHERE id=?", (a["id"],))
        con.commit()
        con.close()
        v = db.verificar_integridade_registro(db.obter_denuncia(a["id"]))
        self.assertEqual(v["status_auditoria"], "VIOLADO")
        self.assertTrue(any("alterad" in p for p in v["problemas"]))

    def test_apagar_registro_quebra_o_elo_seguinte(self):
        a, b, _ = self._tres_denuncias()
        con = sqlite3.connect(db.DB_PATH)
        con.execute("DELETE FROM denuncias WHERE id=?", (a["id"],))
        con.commit()
        con.close()
        v = db.verificar_integridade_registro(db.obter_denuncia(b["id"]))
        self.assertEqual(v["status_auditoria"], "VIOLADO")
        self.assertTrue(any("elo" in p for p in v["problemas"]))

    def test_codigo_de_verificacao_tem_12_caracteres(self):
        from app.security_integrity import formatar_codigo
        a = self._tres_denuncias()[0]
        codigo = formatar_codigo(a["hash_registro"])
        self.assertRegex(codigo, r"^[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")

    def test_triagem_nao_quebra_o_selo(self):
        """Campos da triagem e decisões do gestor mudam depois; o selo cobre só a entrada do cidadão."""
        a = self._tres_denuncias()[0]
        db.atualizar_denuncia(a["id"], status="encaminhada", esfera_final_roteada="Meio Ambiente", nivel_urgencia="ALTO")
        self.assertEqual(db.verificar_integridade_registro(db.obter_denuncia(a["id"]))["status_auditoria"], "INTEGRO")


if __name__ == "__main__":
    unittest.main()
