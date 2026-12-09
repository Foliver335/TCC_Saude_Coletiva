from odoo import fields, models

from .comum import SEL_REGIAO, SEL_UF


class DengueMunicipio(models.Model):
    _name = "dengue.municipio"
    _description = "Município (IBGE)"
    _order = "uf, name"

    name = fields.Char("Município", required=True)
    codigo = fields.Char("Código IBGE", required=True, size=7)
    codigo6 = fields.Char("Código SINAN", required=True, size=6, index=True)
    uf = fields.Selection(SEL_UF, "UF", required=True, index=True)
    regiao = fields.Selection(SEL_REGIAO, "Região", required=True)
    populacao_ids = fields.One2many("dengue.populacao", "municipio_id", "População")

    _sql_constraints = [("codigo_unico", "unique(codigo)", "Município já cadastrado.")]
