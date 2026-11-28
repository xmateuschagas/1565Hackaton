"""Secretarias do Rio, concessionárias e migração do banco."""
import sqlite3
import unittest
from unittest import mock

from tests.base import BancoLimpo
from app import db, triagem


def _modelo_triagem(receptor_extra=None, roteador=None):
    """Simula o modelo: receptor diz que não é dele; roteador decide; revisor aceita."""
    receptor = {"transcricao_audio": "", "descricao_imagem": "", "sintese_fatos": "Poste caído com fio solto",
                "localizacao_identificada": "Rua Barão de Mesquita 500, Tijuca", "pertence_a_minha_esfera": False,
                "justificativa": "Não é da triagem geral", "nivel_urgencia": "ALTO", "confianca": 0.9,
                "inconsistencias": "", "encaminhamento_externo": ""}
    receptor.update(receptor_extra or {})
    revisor = {"aceita": True, "comentario": "ok", "nivel_urgencia_revisado": "ALTO"}
    fila = [receptor, roteador, revisor]
    return mock.patch.object(triagem, "gerar_json", side_effect=lambda *a, **k: fila.pop(0))


class SecretariasDoRio(BancoLimpo):
    def test_nomes_antigos_viram_os_atuais(self):
        self.assertEqual(db.normalizar_esfera("Saúde"), "Saúde (SMS)")
        self.assertEqual(db.normalizar_esfera("Obras e Infraestrutura"), "Conservação e Obras (SECONSERVA / SMO)")
        self.assertEqual(db.normalizar_esfera("Iluminação Pública (Rioluz)"), "Iluminação Pública (Rioluz)")
        self.assertEqual(db.normalizar_esfera("Não sei"), "Não sei")

    def test_toda_secretaria_tem_competencia_descrita(self):
        self.assertEqual(set(db.ESFERAS), set(triagem.COMPETENCIAS))

    def test_fronteira_rioluz_e_light(self):
        self.assertIn("Light", triagem.COMPETENCIAS["Iluminação Pública (Rioluz)"])
        self.assertIn("lâmpada", triagem.COMPETENCIAS["Iluminação Pública (Rioluz)"].lower())
        self.assertIn("fio partido", triagem.COMPETENCIAS["Concessionária / Serviço Externo"])


class MigracaoDoBanco(unittest.TestCase):
    def test_banco_antigo_ganha_colunas_novas_sem_perder_selo(self):
        BancoLimpo.setUp(self)
        d = db.criar_denuncia("Saúde", "relato antigo", None, None)
        con = sqlite3.connect(db.DB_PATH)
        # simula um banco anterior às colunas novas
        con.execute("ALTER TABLE denuncias DROP COLUMN encaminhamento_externo")
        con.execute("ALTER TABLE denuncias DROP COLUMN orientacao_externa")
        con.commit()
        con.close()
        db.init()
        db.init()  # rodar de novo não pode quebrar
        colunas = {r[1] for r in sqlite3.connect(db.DB_PATH).execute("PRAGMA table_info(denuncias)")}
        self.assertTrue({"encaminhamento_externo", "orientacao_externa"} <= colunas)
        self.assertEqual(db.verificar_integridade_registro(db.obter_denuncia(d["id"]))["status_auditoria"], "INTEGRO")


class Concessionarias(BancoLimpo):
    def test_orientacao_vem_do_catalogo(self):
        t = triagem.orientacao_externa("Águas do Rio")
        self.assertIn("0800 195 0 195", t)
        self.assertIn("Iguá", t)
        self.assertIsNone(triagem.orientacao_externa("Empresa Inventada"))

    def test_poste_caido_com_faisca_vai_para_light_e_vira_critico(self):
        d = db.criar_denuncia("Não sei", "Caiu um poste na Rua Barão de Mesquita 500, Tijuca, o bairro está sem luz "
                                         "e tem fio solto dando faísca na calçada.", None, None)
        roteador = {"esfera_final_roteada": "Concessionária / Serviço Externo", "motivo_roteamento": "Rede elétrica",
                    "esferas_alerta": ["Defesa Civil"], "confianca": 0.9, "encaminhamento_externo": "Light"}
        with _modelo_triagem(roteador=roteador):
            r = triagem.processar(d["id"])
        self.assertEqual(r["encaminhamento_externo"], "Light")
        self.assertEqual(r["nivel_urgencia"], "CRÍTICO")
        self.assertIn("0800 021 0196", r["orientacao_externa"])
        self.assertIn("193", r["orientacao_externa"])
        self.assertEqual(db.verificar_integridade_registro(r)["status_auditoria"], "INTEGRO")

    def test_ia_nao_consegue_inventar_concessionaria(self):
        d = db.criar_denuncia("Não sei", "Falta água no prédio desde ontem", None, None)
        roteador = {"esfera_final_roteada": "Concessionária / Serviço Externo", "motivo_roteamento": "x",
                    "esferas_alerta": [], "confianca": 0.9, "encaminhamento_externo": "Empresa Inventada"}
        with _modelo_triagem({"sintese_fatos": "Falta de água no prédio"}, roteador):
            r = triagem.processar(d["id"])
        self.assertIsNone(r["encaminhamento_externo"])
        self.assertIsNone(r["orientacao_externa"])

    def test_lampada_apagada_fica_na_rioluz(self):
        d = db.criar_denuncia("Não sei", "A lâmpada do poste da Praça Saens Peña está apagada há uma semana", None, None)
        roteador = {"esfera_final_roteada": "Iluminação Pública (Rioluz)", "motivo_roteamento": "Lâmpada pública",
                    "esferas_alerta": [], "confianca": 0.9, "encaminhamento_externo": ""}
        with _modelo_triagem({"sintese_fatos": "Lâmpada de poste apagada na praça"}, roteador):
            r = triagem.processar(d["id"])
        self.assertEqual(r["esfera_final_roteada"], "Iluminação Pública (Rioluz)")
        self.assertIsNone(r["encaminhamento_externo"])


if __name__ == "__main__":
    unittest.main()
