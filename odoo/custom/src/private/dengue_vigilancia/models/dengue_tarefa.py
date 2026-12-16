from odoo import fields, models


class DengueTarefa(models.Model):
    _name = "dengue.tarefa"
    _description = "Tarefa do roteiro de usabilidade"
    _order = "name"

    name = fields.Char("Código", required=True)
    descricao = fields.Text("Descrição", required=True)
    tempo_alvo = fields.Float("Tempo-alvo (min)", aggregator=None)
