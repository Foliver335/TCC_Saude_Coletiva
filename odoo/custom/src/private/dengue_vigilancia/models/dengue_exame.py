from odoo import fields, models

TECNICAS = [
    ("sorologia", "Sorologia IgM"),
    ("ns1", "Antígeno NS1"),
    ("rtpcr", "RT-PCR"),
    ("isolamento", "Isolamento viral"),
    ("prnt", "PRNT"),
    ("histopatologia", "Histopatologia"),
    ("imunohistoquimica", "Imuno-histoquímica"),
]


class DengueExame(models.Model):
    _name = "dengue.exame"
    _inherit = "dengue.base.agregada"
    _description = "Exames laboratoriais por técnica (2007 em diante)"
    _rec_name = "id"

    tecnica = fields.Selection(TECNICAS, "Técnica")
    realizados = fields.Integer()
    positivos = fields.Integer()
    com_data = fields.Integer("Com data de coleta")
    ate5 = fields.Integer("Coleta até o 5º dia")
    oportunos = fields.Integer("Coleta na janela indicada")
