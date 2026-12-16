"""Indicadores de alerta por UF ou município e semana epidemiológica.

Dois critérios, apresentados lado a lado:
  * diagrama de controle: casos da semana comparados à mediana e ao 3º quartil
    da mesma semana nos cinco anos anteriores;
  * incidência acumulada em 4 semanas: baixa (< 100), média (100 a 300) e alta
    (> 300 por 100 mil), faixas usadas pelo Ministério da Saúde no LIRAa/painéis.
O nível do InfoDengue, quando importado, serve de validação cruzada.
"""

import numpy as np

from odoo import api, fields, models
from odoo.tools import SQL

from .comum import SEL_UF


def historico_semana(casos, local, semana, anos):
    """Casos da mesma semana nos anos anteriores.

    A semana 53 só existe em alguns anos; nos demais usa-se a semana 52, para
    não comparar com um zero que é apenas efeito do calendário.
    """
    anos_com_53 = {a for (_local, a, s) in casos if s == 53}
    return [
        casos.get(
            (local, a, 52 if semana == 53 and a not in anos_com_53 else semana), 0
        )
        for a in anos
    ]


def classificar(casos, historico, incidencia_4s):
    """Retorna (limite_mediana, limite_q3, nivel)."""
    mediana = float(np.median(historico)) if historico else 0.0
    q3 = float(np.percentile(historico, 75)) if historico else 0.0
    if not historico:
        nivel = "sem_historico"
    elif casos > q3 and casos >= 5:
        nivel = "epidemia" if incidencia_4s > 300 else "alerta"
    elif casos > mediana and casos >= 5:
        nivel = "atencao"
    else:
        nivel = "esperado"
    return mediana, q3, nivel


class DengueAlerta(models.Model):
    _name = "dengue.alerta"
    _description = "Alerta epidemiológico"
    _order = "ano desc, semana desc, uf"
    _log_access = False

    name = fields.Char("Local")
    ano = fields.Integer(index=True, aggregator=None)
    semana = fields.Integer(aggregator=None)
    uf = fields.Selection(SEL_UF, "UF", index=True)
    municipio_id = fields.Many2one("dengue.municipio", "Município", index=True)
    casos = fields.Integer()
    mediana = fields.Float("Mediana de 5 anos", aggregator=None)
    q3 = fields.Float("3º quartil de 5 anos", aggregator=None)
    incidencia_4s = fields.Float("Incidência em 4 semanas", aggregator=None)
    nivel = fields.Selection(
        [
            ("sem_historico", "Sem histórico"),
            ("esperado", "Dentro do esperado"),
            ("atencao", "Atenção"),
            ("alerta", "Alerta"),
            ("epidemia", "Epidemia"),
        ],
        "Nível",
    )

    @api.model
    def calcular(self, ano, uf=None):
        """Calcula alertas do ano: por UF, ou por município da UF informada."""
        cr = self.env.cr
        self.env.flush_all()
        chave = SQL.identifier("municipio_id" if uf else "uf")
        filtro = SQL("AND uf = %s AND municipio_id IS NOT NULL", uf) if uf else SQL()
        cr.execute(
            SQL(
                """SELECT %s, ano, semana, SUM(casos) FROM dengue_agregado
                   WHERE ano BETWEEN %s AND %s AND semana > 0
                   AND uf IS NOT NULL %s GROUP BY 1, 2, 3""",
                chave,
                ano - 5,
                ano,
                filtro,
            )
        )
        casos = {(k, a, s): n for k, a, s, n in cr.fetchall()}
        cr.execute(
            SQL(
                """SELECT DISTINCT ano FROM dengue_agregado
                   WHERE ano >= %s AND ano < %s""",
                ano - 5,
                ano,
            )
        )
        anteriores = [a for (a,) in cr.fetchall()]
        cr.execute(
            SQL(
                """SELECT %s, SUM(p.populacao) FROM dengue_populacao p
                   JOIN dengue_municipio m ON m.id = p.municipio_id
                   WHERE p.ano = %s %s GROUP BY 1""",
                SQL.identifier("m", "id" if uf else "uf"),
                ano,
                SQL("AND m.uf = %s", uf) if uf else SQL(),
            )
        )
        populacao = dict(cr.fetchall())
        nomes = (
            {
                m.id: m.name
                for m in self.env["dengue.municipio"].search([("uf", "=", uf)])
            }
            if uf
            else {u: u for u in populacao}
        )
        self.search(
            [("ano", "=", ano), ("municipio_id", "!=", False), ("uf", "=", uf)]
            if uf
            else [("ano", "=", ano), ("municipio_id", "=", False)]
        ).unlink()
        ultima = max((s for (_k, a, s) in casos if a == ano), default=0)
        valores = []
        for local, pop in populacao.items():
            for semana in range(1, ultima + 1):
                atual = casos.get((local, ano, semana), 0)
                if uf and not atual:
                    continue
                acumulado = sum(
                    casos.get((local, ano, s), 0)
                    for s in range(max(1, semana - 3), semana + 1)
                )
                incidencia = acumulado * 100000 / pop if pop else 0.0
                mediana, q3, nivel = classificar(
                    atual,
                    historico_semana(casos, local, semana, anteriores),
                    incidencia,
                )
                valores.append(
                    {
                        "name": nomes.get(local),
                        "ano": ano,
                        "semana": semana,
                        "uf": uf or local,
                        "municipio_id": local if uf else False,
                        "casos": atual,
                        "mediana": mediana,
                        "q3": q3,
                        "incidencia_4s": incidencia,
                        "nivel": nivel,
                    }
                )
        self.create(valores)
        return len(valores)
