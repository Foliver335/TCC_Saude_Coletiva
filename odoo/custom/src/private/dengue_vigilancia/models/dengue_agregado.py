from odoo import fields, models


class DengueAgregado(models.Model):
    _name = "dengue.agregado"
    _inherit = "dengue.base.agregada"
    _description = "Casos por município e semana epidemiológica"
    _order = "ano desc, semana, uf"
    _rec_name = "id"

    semana = fields.Integer("Semana epidemiológica", aggregator=None)
    municipio_id = fields.Many2one("dengue.municipio", "Município", index=True)
    casos = fields.Integer("Casos prováveis")
    casos_lab = fields.Integer("Confirmados por laboratório")
    sinais_alarme = fields.Integer("Com sinais de alarme")
    graves = fields.Integer()
    obitos = fields.Integer("Óbitos")
    hospitalizados = fields.Integer()
    curas = fields.Integer()
