from odoo import fields, models

from .comum import SEL_UF

SEL_CLASSE = [
    ("1", "Dengue clássico (até 2013)"),
    ("2", "Dengue com complicações (até 2013)"),
    ("3", "Febre hemorrágica (até 2013)"),
    ("4", "Síndrome do choque (até 2013)"),
    ("8", "Inconclusivo"),
    ("10", "Dengue"),
    ("11", "Dengue com sinais de alarme"),
    ("12", "Dengue grave"),
]


class DengueNotificacao(models.Model):
    """Registro individual anonimizado, gravado para as UFs do recorte piloto."""

    _name = "dengue.notificacao"
    _description = "Notificação de dengue"
    _order = "id desc"  # milhões de linhas: ordenar pela chave primária
    _rec_name = "id"
    _log_access = False

    ano = fields.Integer(index=True, aggregator=None)
    semana = fields.Integer("Semana epidemiológica", aggregator=None)
    data_notificacao = fields.Date("Notificação")
    data_sintomas = fields.Date("Início dos sintomas")
    uf = fields.Selection(SEL_UF, "UF de residência", index=True)
    municipio_id = fields.Many2one("dengue.municipio", "Município de residência")
    municipio_notificacao_id = fields.Many2one(
        "dengue.municipio", "Município de notificação"
    )
    divergencia = fields.Boolean("Residência ≠ notificação")
    duplicidade = fields.Boolean("Possível duplicidade")
    sexo = fields.Selection([("F", "Feminino"), ("M", "Masculino"), ("I", "Ignorado")])
    idade = fields.Integer(aggregator="avg")
    faixa = fields.Char("Faixa etária")
    classificacao = fields.Selection(SEL_CLASSE, "Classificação final")
    criterio = fields.Selection(
        [
            ("1", "Laboratorial"),
            ("2", "Clínico-epidemiológico"),
            ("3", "Em investigação"),
        ],
        "Critério",
    )
    evolucao = fields.Selection(
        [
            ("1", "Cura"),
            ("2", "Óbito pelo agravo"),
            ("3", "Óbito por outras causas"),
            ("4", "Óbito em investigação"),
            ("9", "Ignorado"),
        ],
        "Evolução",
    )
    hospitalizado = fields.Boolean()
    grave = fields.Boolean("Caso grave")
    obito = fields.Boolean("Óbito por dengue")
    sorotipo = fields.Selection([(s, f"DENV-{s}") for s in "1234"])
