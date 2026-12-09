from odoo import fields, models

from .comum import SEL_REGIAO, SEL_UF


class DengueBaseAgregada(models.AbstractModel):
    _name = "dengue.base.agregada"
    _description = "Campos comuns das tabelas agregadas"
    _log_access = False

    ano = fields.Integer(index=True, aggregator=None)
    uf = fields.Selection(SEL_UF, "UF", index=True)
    regiao = fields.Selection(SEL_REGIAO, "Região")
