import json
import os

import plotly

from odoo import http
from odoo.http import request

PAINEIS = {"serie_semanal", "piramide", "alertas", "mapa"}


class DengueVigilancia(http.Controller):
    def _filtros(self, ano, local):
        painel = request.env["dengue.painel"]
        validos = {codigo for codigo, _nome in painel.opcoes()["locais"]}
        if not (ano or "").isdigit() or local not in validos:
            raise request.not_found()
        return painel, int(ano), local

    def _verificar_acesso(self):
        if not request.env.user.has_group("dengue_vigilancia.group_leitor"):
            raise request.not_found()

    @http.route("/dengue_vigilancia/painel/<string:nome>", type="http", auth="user")
    def painel(self, nome, ano=None, local="", indicador="incidencia", **kwargs):
        self._verificar_acesso()
        if nome not in PAINEIS:
            raise request.not_found()
        painel, ano, local = self._filtros(ano, local)
        argumentos = [ano, local]
        if nome == "mapa":
            argumentos.append(indicador)
        return request.make_response(
            getattr(painel, nome)(*argumentos),
            headers=[("Content-Type", "text/html; charset=utf-8")],
        )

    @http.route("/dengue_vigilancia/geojson", type="http", auth="user")
    def geojson(self, ano=None, local="CO", **kwargs):
        self._verificar_acesso()
        painel, ano, local = self._filtros(ano, local)
        nome = f"dengue_{local or 'BR'}_{ano}.geojson"
        return request.make_response(
            json.dumps(painel.geojson(ano, local)),
            headers=[
                ("Content-Type", "application/geo+json"),
                ("Content-Disposition", http.content_disposition(nome)),
            ],
        )

    @http.route("/dengue_vigilancia/plotly.js", type="http", auth="user")
    def plotly_js(self, **kwargs):
        caminho = os.path.join(
            os.path.dirname(plotly.__file__), "package_data", "plotly.min.js"
        )
        with open(caminho, "rb") as arquivo:
            conteudo = arquivo.read()
        return request.make_response(
            conteudo,
            headers=[
                ("Content-Type", "application/javascript"),
                ("Cache-Control", "private, max-age=604800"),
            ],
        )
