"""Assistente para fontes complementares e cálculo de alertas."""

import base64

from odoo import fields, models
from odoo.exceptions import UserError

from ..models.comum import SEL_UF


class DengueImportarArquivo(models.TransientModel):
    _name = "dengue.importar.arquivo"
    _description = "Importar InfoDengue/TabNet ou calcular alertas"

    tipo = fields.Selection(
        [
            ("sim", "TabNet: óbitos (SIM)"),
            ("sih", "TabNet: internações (SIH)"),
            ("infodengue", "InfoDengue"),
            ("alerta", "Calcular alertas"),
        ],
        required=True,
        default="sim",
    )
    arquivo = fields.Binary("Arquivo CSV")
    municipio_id = fields.Many2one("dengue.municipio", "Município")
    ano_inicial = fields.Integer(default=2024)
    ano_final = fields.Integer(default=2025)
    uf = fields.Selection(SEL_UF, "UF (vazio: comparar UFs)")

    def _texto(self):
        if not self.arquivo:
            raise UserError(self.env._("Selecione o arquivo CSV."))
        dados = self.with_context(bin_size=False).arquivo
        conteudo = base64.b64decode(dados)
        try:
            return conteudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            return conteudo.decode("latin-1")

    def action_confirmar(self):
        self.ensure_one()
        if self.tipo in ("sim", "sih"):
            total = self.env["dengue.datasus"].carregar_tabnet(self._texto(), self.tipo)
        elif self.tipo == "infodengue":
            if not self.municipio_id:
                raise UserError(self.env._("Informe o município."))
            modelo = self.env["dengue.infodengue"]
            if self.arquivo:
                total = modelo.carregar_csv(self.municipio_id, self._texto())
            else:
                total = modelo.baixar(
                    self.municipio_id, self.ano_inicial, self.ano_final
                )
        else:
            alerta = self.env["dengue.alerta"]
            total = sum(
                alerta.calcular(ano, self.uf or None)
                for ano in range(self.ano_inicial, self.ano_final + 1)
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("%s registros processados.", total),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
