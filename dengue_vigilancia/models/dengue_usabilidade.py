"""Avaliação de usabilidade (ISO 9241-11): instrumento do Apêndice J do TCC."""

import statistics

from odoo import api, fields, models
from odoo.exceptions import ValidationError

LIKERT = [
    ("1", "1 - Discordo totalmente"),
    ("2", "2"),
    ("3", "3"),
    ("4", "4"),
    ("5", "5 - Concordo totalmente"),
]
AFIRMACOES = [
    "O módulo é fácil de aprender.",
    "Consegui encontrar as informações de que precisava.",
    "Os indicadores apresentados (incidência, letalidade e confirmação "
    "laboratorial) são claros.",
    "Os gráficos e as tabelas facilitam a interpretação dos dados.",
    "Os filtros e os agrupamentos funcionam como eu esperava.",
    "O tempo necessário para obter as informações é adequado à rotina da vigilância.",
    "Os termos e os rótulos usados são compatíveis com a linguagem da vigilância "
    "epidemiológica.",
    "A ferramenta poderia apoiar o acompanhamento rotineiro da dengue no meu "
    "serviço.",
    "Eu me sentiria seguro ao usar o módulo no trabalho.",
    "De modo geral, estou satisfeito com o módulo.",
]


class DengueUsabilidade(models.Model):
    _name = "dengue.usabilidade"
    _description = "Sessão de avaliação de usabilidade"

    name = fields.Char(
        "Código do participante", required=True, help="Sem nome: use P01, P02..."
    )
    consentimento = fields.Boolean(
        "Consentimento registrado",
        help="A necessidade de apreciação por CEP/Conep deve ser decidida antes "
        "de aplicar o instrumento.",
    )
    perfil = fields.Char("Profissão e área de atuação")
    experiencia = fields.Float("Experiência na área (anos)", aggregator="avg")
    data = fields.Date(default=fields.Date.context_today)
    tarefa_ids = fields.One2many(
        "dengue.usabilidade.tarefa",
        "sessao_id",
        "Tarefas",
        compute="_compute_tarefas",
        store=True,
        readonly=False,
    )
    s1 = fields.Selection(LIKERT, AFIRMACOES[0])
    s2 = fields.Selection(LIKERT, AFIRMACOES[1])
    s3 = fields.Selection(LIKERT, AFIRMACOES[2])
    s4 = fields.Selection(LIKERT, AFIRMACOES[3])
    s5 = fields.Selection(LIKERT, AFIRMACOES[4])
    s6 = fields.Selection(LIKERT, AFIRMACOES[5])
    s7 = fields.Selection(LIKERT, AFIRMACOES[6])
    s8 = fields.Selection(LIKERT, AFIRMACOES[7])
    s9 = fields.Selection(LIKERT, AFIRMACOES[8])
    s10 = fields.Selection(LIKERT, AFIRMACOES[9])
    dificuldades = fields.Text("Principais dificuldades")
    faltou = fields.Text("O que faltou no módulo")
    sugestoes = fields.Text("Indicadores ou funções a acrescentar")
    eficacia = fields.Float(
        "Eficácia (% sem ajuda)", compute="_compute_medidas", store=True,
        aggregator="avg",
    )  # fmt: skip
    satisfacao = fields.Float(
        "Satisfação média", compute="_compute_medidas", store=True, aggregator="avg"
    )

    @api.depends("name")
    def _compute_tarefas(self):
        tarefas = self.env["dengue.tarefa"].search([])
        for r in self:
            if not r.tarefa_ids:
                r.tarefa_ids = [
                    fields.Command.create({"tarefa_id": t.id}) for t in tarefas
                ]

    @api.depends("tarefa_ids.resultado", *(f"s{i}" for i in range(1, 11)))
    def _compute_medidas(self):
        for r in self:
            feitas = r.tarefa_ids.filtered("resultado")
            r.eficacia = (
                100 * len(feitas.filtered(lambda t: t.resultado == "ok")) / len(feitas)
                if feitas
                else 0.0
            )
            notas = [int(r[f"s{i}"]) for i in range(1, 11) if r[f"s{i}"]]
            r.satisfacao = statistics.mean(notas) if notas else 0.0

    @api.constrains("consentimento", "s1", "tarefa_ids")
    def _check_consentimento(self):
        for r in self:
            respondeu = r.s1 or any(r.tarefa_ids.mapped("resultado"))
            if respondeu and not r.consentimento:
                raise ValidationError(
                    self.env._("Registre o consentimento antes das respostas.")
                )
