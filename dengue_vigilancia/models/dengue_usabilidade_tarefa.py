from odoo import fields, models
from odoo.exceptions import UserError


class DengueUsabilidadeTarefa(models.Model):
    _name = "dengue.usabilidade.tarefa"
    _description = "Resultado de tarefa na sessão de usabilidade"
    _order = "tarefa_id"

    sessao_id = fields.Many2one("dengue.usabilidade", required=True, ondelete="cascade")
    tarefa_id = fields.Many2one("dengue.tarefa", "Tarefa", required=True)
    descricao = fields.Text(related="tarefa_id.descricao")
    tempo_alvo = fields.Float(related="tarefa_id.tempo_alvo")
    inicio = fields.Datetime("Início", readonly=True)
    minutos = fields.Float("Tempo (min)", aggregator="avg")
    resultado = fields.Selection(
        [("ok", "Concluída"), ("ajuda", "Com ajuda"), ("nao", "Não concluída")]
    )

    def action_iniciar(self):
        self.inicio = fields.Datetime.now()

    def action_parar(self):
        for r in self:
            if not r.inicio:
                raise UserError(self.env._("Inicie a tarefa antes de parar."))
            r.minutos = (fields.Datetime.now() - r.inicio).total_seconds() / 60
