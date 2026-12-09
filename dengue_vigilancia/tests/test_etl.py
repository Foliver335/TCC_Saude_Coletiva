import os

import pandas as pd

from odoo.tests import BaseCase, tagged

from ..etl import sinan
from .common import REGISTROS, arquivo_csv


@tagged("post_install", "-at_install")
class TestEtl(BaseCase):
    def setUp(self):
        super().setUp()
        self.caminho = arquivo_csv(REGISTROS)
        self.addCleanup(os.remove, self.caminho)

    def test_totais(self):
        totais = sinan.processar(self.caminho, 2024)["totais"]
        self.assertEqual(totais["lidos"], 5)
        self.assertEqual(totais["descartados"], 1)
        self.assertEqual(totais["provaveis"], 4)
        self.assertEqual(totais["obitos"], 1)
        self.assertEqual(totais["duplicidades"], 1)
        self.assertEqual(totais["divergencias"], 1)

    def test_excluir_duplicidades_entre_blocos(self):
        resultado = sinan.processar(
            self.caminho, 2024, excluir_duplicidades=True, tamanho=1
        )
        self.assertEqual(resultado["totais"]["provaveis"], 3)

    def test_leiaute_antigo(self):
        bloco = pd.DataFrame(
            {
                "SEM_PRI": ["292000"],
                "NU_IDADE": ["A013"],
                "SG_UF": ["AC"],
                "ID_MN_RESI": ["1200401"],
                "CON_CLASSI": ["1"],
                "CON_CRITER": ["1"],
            }
        )
        linha = sinan.normalizar(bloco, 2000).iloc[0]
        self.assertEqual(
            (linha.semana, linha.idade, linha.uf, linha.municipio, linha.casos_lab),
            (29, 13, "AC", "120040", 1),
        )
