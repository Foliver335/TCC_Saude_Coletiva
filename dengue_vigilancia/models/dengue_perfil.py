from odoo import fields, models

from ..etl.sinan import ROTULOS


class DenguePerfil(models.Model):
    _name = "dengue.perfil"
    _inherit = "dengue.base.agregada"
    _description = "Casos por sexo e faixa etária"
    _rec_name = "id"

    municipio_id = fields.Many2one("dengue.municipio", "Município", index=True)
    sexo = fields.Selection([("F", "Feminino"), ("M", "Masculino"), ("I", "Ignorado")])
    faixa = fields.Selection(
        [(r, r) for r in ROTULOS] + [("ign", "Ignorada")], "Faixa etária"
    )
    casos = fields.Integer("Casos prováveis")
    obitos = fields.Integer("Óbitos")
    hospitalizados = fields.Integer()
    curas = fields.Integer()
