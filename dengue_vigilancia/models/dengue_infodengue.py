"""InfoDengue (Fiocruz): alerta semanal por município, para validação cruzada."""

import csv
import io

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

URL_INFODENGUE = "https://info.dengue.mat.br/api/alertcity"


class DengueInfodengue(models.Model):
    _name = "dengue.infodengue"
    _description = "InfoDengue: alerta semanal por município"
    _order = "ano desc, semana desc"
    _log_access = False

    municipio_id = fields.Many2one(
        "dengue.municipio", "Município", required=True, index=True
    )
    ano = fields.Integer(index=True, aggregator=None)
    semana = fields.Integer(aggregator=None)
    casos = fields.Integer("Casos (InfoDengue)")
    casos_estimados = fields.Float("Casos estimados")
    nivel = fields.Selection(
        [("1", "Verde"), ("2", "Amarelo"), ("3", "Laranja"), ("4", "Vermelho")],
        "Nível",
    )
    rt = fields.Float(aggregator=None)
    casos_sinan = fields.Integer("Casos (SINAN)", compute="_compute_sinan")
    diferenca = fields.Float(
        "Diferença SINAN × InfoDengue (%)", compute="_compute_sinan"
    )

    _sql_constraints = [
        ("unico", "unique(municipio_id, ano, semana)", "Semana já importada.")
    ]

    @api.depends("municipio_id", "ano", "semana", "casos")
    def _compute_sinan(self):
        totais = {
            (m.id, a, s): n
            for m, a, s, n in self.env["dengue.agregado"]._read_group(
                [
                    ("municipio_id", "in", self.municipio_id.ids),
                    ("ano", "in", self.mapped("ano")),
                ],
                ["municipio_id", "ano", "semana"],
                ["casos:sum"],
            )
        }
        for r in self:
            r.casos_sinan = totais.get((r.municipio_id.id, r.ano, r.semana), 0)
            r.diferenca = (r.casos_sinan - r.casos) * 100 / r.casos if r.casos else 0.0

    @api.model
    def carregar_csv(self, municipio, texto):
        """Grava a resposta CSV da API do InfoDengue. Devolve nº de semanas."""
        valores = []
        for linha in csv.DictReader(io.StringIO(texto)):
            se = int(float(linha["SE"]))
            valores.append(
                {
                    "municipio_id": municipio.id,
                    "ano": se // 100,
                    "semana": se % 100,
                    "casos": int(float(linha.get("casos") or 0)),
                    "casos_estimados": float(linha.get("casos_est") or 0),
                    "nivel": str(int(float(linha["nivel"]))),
                    "rt": float(linha.get("Rt") or 0),
                }
            )
        for ano in {v["ano"] for v in valores}:
            semanas = [v["semana"] for v in valores if v["ano"] == ano]
            self.search(
                [
                    ("municipio_id", "=", municipio.id),
                    ("ano", "=", ano),
                    ("semana", "in", semanas),
                ]
            ).unlink()
        self.create(valores)
        return len(valores)

    @api.model
    def baixar(self, municipio, ano_inicial, ano_final):
        parametros = {
            "geocode": municipio.codigo,
            "disease": "dengue",
            "format": "csv",
            "ew_start": 1,
            "ew_end": 53,
            "ey_start": ano_inicial,
            "ey_end": ano_final,
        }
        try:
            resposta = requests.get(URL_INFODENGUE, params=parametros, timeout=120)
            resposta.raise_for_status()
        except requests.RequestException as erro:
            raise UserError(
                self.env._("Falha ao consultar o InfoDengue: %s", erro)
            ) from erro
        return self.carregar_csv(municipio, resposta.content.decode("utf-8"))
