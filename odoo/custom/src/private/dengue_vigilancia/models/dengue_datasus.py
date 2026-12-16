"""TabNet/DATASUS: óbitos (SIM) e internações (SIH)."""

import csv
import io
import re

from odoo import api, fields, models
from odoo.exceptions import UserError


class DengueDatasus(models.Model):
    _name = "dengue.datasus"
    _description = "Óbitos (SIM) e internações (SIH) por município e ano"
    _order = "ano desc"
    _log_access = False

    municipio_id = fields.Many2one(
        "dengue.municipio", "Município", required=True, index=True
    )
    uf = fields.Selection(related="municipio_id.uf", store=True)
    ano = fields.Integer(index=True, aggregator=None)
    sistema = fields.Selection(
        [("sim", "SIM - óbitos"), ("sih", "SIH - internações")], required=True
    )
    quantidade = fields.Integer()

    _sql_constraints = [
        ("unico", "unique(municipio_id, ano, sistema)", "Registro já importado.")
    ]

    @api.model
    def carregar_tabnet(self, texto, sistema):
        """Lê o CSV do TabNet com Linha = Município e Coluna = Ano."""
        municipios = {
            m["codigo6"]: m["id"]
            for m in self.env["dengue.municipio"].search_read([], ["codigo6"])
        }
        anos, valores = [], {}
        for linha in csv.reader(io.StringIO(texto), delimiter=";"):
            if not anos:
                if linha and linha[0].lower().startswith("munic"):
                    anos = [
                        int(c) if re.fullmatch(r"\d{4}", c.strip()) else None
                        for c in linha[1:]
                    ]
                continue
            achado = re.match(r"\s*(\d{6})", linha[0] if linha else "")
            if not achado:
                continue
            codigo = achado.group(1)
            if codigo.startswith("53"):
                codigo = "530010"
            if codigo not in municipios:
                continue
            for ano, celula in zip(anos, linha[1:], strict=False):
                celula = celula.strip().replace(".", "")
                if ano and celula.isdigit():
                    chave = (municipios[codigo], ano)
                    valores[chave] = valores.get(chave, 0) + int(celula)
        if not valores:
            raise UserError(
                self.env._(
                    "Nenhum dado reconhecido. No TabNet, use Linha = Município, "
                    "Coluna = Ano e a opção de colunas separadas por ';'."
                )
            )
        self.search(
            [("sistema", "=", sistema), ("ano", "in", [a for _m, a in valores])]
        ).unlink()
        self.create(
            [
                {"municipio_id": m, "ano": a, "sistema": sistema, "quantidade": q}
                for (m, a), q in valores.items()
            ]
        )
        return len(valores)
