from odoo import fields, models


class DengueSorotipo(models.Model):
    _name = "dengue.sorotipo"
    _inherit = "dengue.base.agregada"
    _description = "Casos com sorotipo identificado"
    _rec_name = "id"

    sorotipo = fields.Selection([(s, f"DENV-{s}") for s in "1234"])
    casos = fields.Integer()
