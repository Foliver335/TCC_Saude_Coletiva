import base64
import os

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from ..models.dengue_alerta import classificar, historico_semana
from .common import REGISTROS, arquivo_csv


def importar(env, ano=2024):
    caminho = arquivo_csv(REGISTROS)
    importacao = env["dengue.importacao"].create(
        {"ano": ano, "origem": caminho, "ufs_piloto": "DF"}
    )
    importacao.action_importar_agora()
    os.remove(caminho)
    return importacao


@tagged("post_install", "-at_install")
class TestDengue(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["dengue.importacao"].search([("ano", "in", (2023, 2024))]).unlink()
        cls.importacao = importar(cls.env)

    def _indicador(self, nivel, **filtros):
        dominio = [("ano", "=", 2024), ("nivel", "=", nivel)]
        dominio += [(campo, "=", valor) for campo, valor in filtros.items()]
        return self.env["dengue.indicador"].search(dominio)

    def test_referencias_ibge(self):
        self.assertGreater(self.env["dengue.municipio"].search_count([]), 5500)

    def test_notificacoes_so_do_piloto(self):
        notificacoes = self.env["dengue.notificacao"].search([("ano", "=", 2024)])
        self.assertEqual(len(notificacoes), 3)
        self.assertEqual(notificacoes.mapped("uf"), ["DF"] * 3)
        self.assertEqual(len(notificacoes.filtered("grave")), 1)

    def test_taxas_calculadas_sobre_somas(self):
        brasil = self._indicador("brasil")
        centro = self._indicador("regiao", regiao="CO")
        df = self._indicador("uf", uf="DF")
        self.assertEqual((brasil.casos, df.casos, brasil.obitos), (4, 3, 1))
        self.assertAlmostEqual(brasil.letalidade, 25.0)
        self.assertAlmostEqual(centro.prop_lab, 75.0)
        self.assertAlmostEqual(df.incidencia, 3 * 100000 / df.populacao, 1)
        # Brasil usa a população do país inteiro, não só a dos locais com casos
        self.assertGreater(brasil.populacao, 200_000_000)

    def test_reimportar_substitui(self):
        caminho = arquivo_csv(REGISTROS)
        self.addCleanup(os.remove, caminho)
        self.importacao.origem = caminho
        self.importacao.action_importar_agora()
        self.assertEqual(self._indicador("brasil").casos, 4)

    def test_importar_arquivo_enviado(self):
        caminho = arquivo_csv(REGISTROS)
        self.addCleanup(os.remove, caminho)
        with open(caminho, "rb") as f:
            conteudo = base64.b64encode(f.read())
        self.importacao.write(
            {"origem": False, "arquivo": conteudo, "arquivo_nome": "DENGBR24.csv"}
        )
        self.importacao.action_importar_agora()
        self.assertEqual(self.importacao.state, "concluida")
        self.assertEqual(self._indicador("brasil").casos, 4)

    def test_arquivo_enviado_formato_invalido(self):
        self.importacao.write(
            {"arquivo": base64.b64encode(b"x"), "arquivo_nome": "a.xlsx"}
        )
        with self.assertRaises(UserError):
            self.importacao.action_importar_agora()

    def test_arquivo_sem_colunas_do_sinan(self):
        agregado = "ano;semana;codigo_ibge;casos\n2024;1;5300108;3\n"
        self.importacao.write(
            {
                "arquivo": base64.b64encode(agregado.encode()),
                "arquivo_nome": "dengue_tratado_2024.csv",
            }
        )
        casos = self._indicador("brasil").casos
        with self.assertRaises(UserError):
            self.importacao.action_importar_agora()
        self.assertEqual(self._indicador("brasil").casos, casos)

    def test_exames(self):
        pcr = self.env["dengue.exame"].search(
            [("ano", "=", 2024), ("tecnica", "=", "rtpcr"), ("uf", "=", "DF")]
        )
        self.assertEqual((pcr.realizados, pcr.ate5), (2, 2))

    def test_classificacao_de_alerta(self):
        self.assertEqual(classificar(3, [1, 1, 1], 1)[2], "esperado")
        self.assertEqual(classificar(50, [10, 20, 30], 50)[2], "alerta")
        self.assertEqual(classificar(50, [10, 20, 30], 400)[2], "epidemia")
        self.assertEqual(classificar(50, [], 400)[2], "sem_historico")
        self.assertTrue(self.env["dengue.alerta"].calcular(2024))
        self.assertTrue(self.env["dengue.alerta"].calcular(2024, "DF"))

    def test_semana_53(self):
        casos = {("DF", 2020, 53): 7, ("DF", 2021, 52): 9}
        self.assertEqual(historico_semana(casos, "DF", 53, [2020, 2021]), [7, 9])

    def test_paineis(self):
        painel = self.env["dengue.painel"]
        importar(self.env, 2023)
        self.env["dengue.alerta"].calcular(2024)
        self.assertIn("plotly", painel.serie_semanal(2024, "DF"))
        self.assertIn("Feminino", painel.piramide(2024, "CO"))
        mapa = painel.mapa(2024, "DF")
        self.assertIn("leaflet", mapa)
        # sem Referer, o OpenStreetMap recusa as imagens do mapa de fundo
        self.assertIn('"referrerPolicy": "strict-origin-when-cross-origin"', mapa)
        self.assertTrue(painel.geojson(2024, "CO")["features"])
        self.assertIn("Alertas", painel.alertas(2024))

    def test_tabnet(self):
        texto = '"SIM"\n"Município";"2024";"Total"\n"530010 Brasília";"1.012";"1.012"\n'
        self.assertEqual(self.env["dengue.datasus"].carregar_tabnet(texto, "sim"), 1)
        registro = self.env["dengue.datasus"].search([("ano", "=", 2024)])
        self.assertEqual(registro.quantidade, 1012)

    def test_infodengue(self):
        municipio = self.env["dengue.municipio"].search([("codigo", "=", "5300108")])
        texto = "SE,casos,casos_est,nivel,Rt\n202410,2,2.0,4,1.1\n"
        self.env["dengue.infodengue"].carregar_csv(municipio, texto)
        semana = self.env["dengue.infodengue"].search(
            [("municipio_id", "=", municipio.id), ("ano", "=", 2024)]
        )
        self.assertEqual((semana.casos_sinan, semana.nivel), (3, "4"))

    def test_usabilidade(self):
        sessao = self.env["dengue.usabilidade"].create({"name": "TESTE"})
        self.assertEqual(len(sessao.tarefa_ids), 6)
        with self.assertRaises(ValidationError):
            sessao.s1 = "5"
        sessao.write({"consentimento": True, "s1": "5", "s2": "4"})
        primeira = Command.update(sessao.tarefa_ids[0].id, {"resultado": "ok"})
        sessao.write({"tarefa_ids": [primeira]})
        self.assertEqual((sessao.satisfacao, sessao.eficacia), (4.5, 100.0))

    def test_perfil_de_consulta_nao_edita(self):
        leitor = new_test_user(
            self.env, login="leitor_dengue", groups="dengue_vigilancia.group_leitor"
        )
        indicador = self._indicador("brasil").with_user(leitor)
        self.assertEqual(indicador.casos, 4)
        with self.assertRaises(AccessError):
            indicador.write({"casos": 0})


@tagged("post_install", "-at_install")
class TestDengueHttp(HttpCase):
    def test_rotas(self):
        self.env["dengue.importacao"].search([("ano", "=", 2024)]).unlink()
        importar(self.env)
        new_test_user(
            self.env, login="gestor_dengue", groups="dengue_vigilancia.group_gestor"
        )
        new_test_user(self.env, login="sem_grupo_dengue")
        url = "/dengue_vigilancia/painel/mapa?ano=2024&local=DF"
        self.authenticate("gestor_dengue", "gestor_dengue")
        self.assertEqual(self.url_open(url).status_code, 200)
        self.assertEqual(self.url_open("/dengue_vigilancia/plotly.js").status_code, 200)
        self.assertEqual(
            self.url_open("/dengue_vigilancia/geojson?ano=2024&local=DF").status_code,
            200,
        )
        invalida = "/dengue_vigilancia/painel/mapa?ano=x&local=DF"
        self.assertEqual(self.url_open(invalida).status_code, 404)
        self.authenticate("sem_grupo_dengue", "sem_grupo_dengue")
        self.assertEqual(self.url_open(url).status_code, 404)
