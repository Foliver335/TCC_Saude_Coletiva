from odoo import fields, models

VARIAVEIS = [
    ("sexo", "Sexo"),
    ("raca", "Raça/cor"),
    ("escolaridade", "Escolaridade"),
    ("evolucao", "Evolução"),
    ("criterio", "Critério"),
    ("hospitalizacao", "Hospitalização"),
]


class DengueQualidade(models.Model):
    _name = "dengue.qualidade"
    _inherit = "dengue.base.agregada"
    _description = "Incompletude das variáveis"
    _rec_name = "id"

    variavel = fields.Selection(VARIAVEIS, "Variável")
    total = fields.Integer("Registros")
    incompletos = fields.Integer("Em branco ou ignorados")
