from odoo import fields, models


class DenguePopulacao(models.Model):
    _name = "dengue.populacao"
    _description = "População por município e ano"
    _order = "ano desc"
    _log_access = False

    municipio_id = fields.Many2one(
        "dengue.municipio", "Município", required=True, ondelete="cascade", index=True
    )
    ano = fields.Integer(required=True, index=True, aggregator=None)
    populacao = fields.Integer("População")
    fonte = fields.Selection(
        [
            ("censo", "Censo"),
            ("estimativa", "Estimativa"),
            ("interpolacao", "Interpolação"),
            ("repetido", "Último valor repetido"),
        ]
    )

    _sql_constraints = [
        ("mun_ano_unico", "unique(municipio_id, ano)", "População já informada.")
    ]
