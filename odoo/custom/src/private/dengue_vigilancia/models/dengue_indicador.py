from odoo import api, fields, models
from odoo.tools import SQL

from .comum import SEL_REGIAO, SEL_UF

SEL_NIVEL = [
    ("brasil", "Brasil"),
    ("regiao", "Região"),
    ("uf", "UF"),
    ("municipio", "Município"),
]


class DengueIndicador(models.Model):
    """Indicadores calculados sobre numeradores e denominadores somados.

    As taxas não têm agregador: somar ou tirar a média de taxas daria valores
    errados. Para outro recorte territorial, use o campo "nível".
    """

    _name = "dengue.indicador"
    _description = "Indicadores epidemiológicos"
    _order = "ano desc, nivel, uf, municipio_id"
    _log_access = False

    name = fields.Char("Local")
    ano = fields.Integer(index=True, aggregator=None)
    nivel = fields.Selection(SEL_NIVEL, "Nível", index=True)
    regiao = fields.Selection(SEL_REGIAO, "Região")
    uf = fields.Selection(SEL_UF, "UF", index=True)
    municipio_id = fields.Many2one("dengue.municipio", "Município")
    populacao = fields.Integer("População")
    casos = fields.Integer("Casos prováveis")
    casos_lab = fields.Integer("Confirmados por laboratório")
    sinais_alarme = fields.Integer("Com sinais de alarme")
    graves = fields.Integer()
    obitos = fields.Integer("Óbitos")
    hospitalizados = fields.Integer()
    incidencia = fields.Float("Incidência /100 mil", digits=(16, 1), aggregator=None)
    mortalidade = fields.Float("Mortalidade /100 mil", digits=(16, 2), aggregator=None)
    letalidade = fields.Float("Letalidade (%)", digits=(16, 3), aggregator=None)
    prop_graves = fields.Float("Casos graves (%)", digits=(16, 3), aggregator=None)
    prop_lab = fields.Float(
        "Confirmação laboratorial (%)", digits=(16, 1), aggregator=None
    )

    @api.model
    def recalcular(self, anos):
        """Reconstrói os indicadores dos anos informados."""
        self.env.flush_all()
        anos = list(anos)
        self.env.cr.execute(
            SQL("DELETE FROM dengue_indicador WHERE ano = ANY(%s)", anos)
        )
        for nivel in ("brasil", "regiao", "uf", "municipio"):
            self.env.cr.execute(self._sql_nivel(nivel, anos))
        self.invalidate_model()

    def _sql_nivel(self, nivel, anos):
        """INSERT dos indicadores de um nível territorial."""
        colunas = {
            "brasil": [],
            "regiao": ["regiao"],
            "uf": ["regiao", "uf"],
            "municipio": ["regiao", "uf", "municipio_id"],
        }[nivel]
        nome = {
            "brasil": SQL("'Brasil'"),
            "regiao": SQL("c.regiao"),
            "uf": SQL("c.uf"),
            "municipio": SQL("mu.name || ' - ' || c.uf"),
        }[nivel]

        def lista(partes):
            return SQL("").join(SQL("%s, ", p) for p in partes)

        casos = [SQL.identifier("a", c) for c in colunas]
        populacao = [
            SQL.identifier("m", "id" if c == "municipio_id" else c) for c in colunas
        ]
        juncao = SQL(" AND ").join(
            SQL("%s = %s", SQL.identifier("pop", c), SQL.identifier("c", c))
            for c in ["ano", *colunas]
        )
        return SQL(
            """
            INSERT INTO dengue_indicador (
                name, ano, nivel, %(destino)s populacao, casos, casos_lab, graves,
                sinais_alarme, obitos, hospitalizados, incidencia, mortalidade,
                letalidade, prop_graves, prop_lab)
            SELECT %(nome)s, c.ano, %(nivel)s, %(origem)s pop.populacao, c.casos,
                c.casos_lab, c.graves, c.sinais_alarme, c.obitos, c.hospitalizados,
                c.casos * 100000.0 / NULLIF(pop.populacao, 0),
                c.obitos * 100000.0 / NULLIF(pop.populacao, 0),
                c.obitos * 100.0 / NULLIF(c.casos, 0),
                c.graves * 100.0 / NULLIF(c.casos, 0),
                c.casos_lab * 100.0 / NULLIF(c.casos, 0)
            FROM (
                SELECT a.ano, %(sel_casos)s SUM(a.casos) AS casos,
                    SUM(a.casos_lab) AS casos_lab, SUM(a.graves) AS graves,
                    SUM(a.sinais_alarme) AS sinais_alarme, SUM(a.obitos) AS obitos,
                    SUM(a.hospitalizados) AS hospitalizados
                FROM dengue_agregado a
                WHERE a.ano = ANY(%(anos)s) %(filtro)s
                GROUP BY %(por_casos)s
            ) c
            LEFT JOIN (
                SELECT p.ano, %(sel_pop)s SUM(p.populacao) AS populacao
                FROM dengue_populacao p
                JOIN dengue_municipio m ON m.id = p.municipio_id
                WHERE p.ano = ANY(%(anos)s)
                GROUP BY %(por_pop)s
            ) pop ON %(juncao)s
            %(extra)s
            """,
            destino=lista(SQL.identifier(c) for c in colunas),
            nome=nome,
            nivel=nivel,
            origem=lista(SQL.identifier("c", c) for c in colunas),
            sel_casos=lista(casos),
            sel_pop=lista(
                SQL("%s AS %s", p, SQL.identifier(c))
                for p, c in zip(populacao, colunas, strict=True)
            ),
            anos=anos,
            filtro=SQL("AND %s IS NOT NULL", casos[-1]) if casos else SQL(),
            por_casos=SQL(", ").join([SQL("a.ano"), *casos]),
            por_pop=SQL(", ").join([SQL("p.ano"), *populacao]),
            juncao=juncao,
            extra=SQL("JOIN dengue_municipio mu ON mu.id = c.municipio_id")
            if nivel == "municipio"
            else SQL(),
        )
