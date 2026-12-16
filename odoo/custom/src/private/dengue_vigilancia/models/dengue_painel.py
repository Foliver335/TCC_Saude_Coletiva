"""Painéis em Plotly e mapa em Folium, gerados a partir das tabelas agregadas."""

import gzip
import json

import folium
import plotly.graph_objects as go

from odoo import api, models
from odoo.tools import file_path

from ..etl.sinan import ROTULOS
from .comum import SEL_UF

CENTRO_OESTE = ["DF", "GO", "MS", "MT"]
INDICADORES = {
    "incidencia": "Incidência por 100 mil",
    "casos": "Casos prováveis",
    "mortalidade": "Mortalidade por 100 mil",
    "letalidade": "Letalidade (%)",
    "prop_lab": "Confirmação laboratorial (%)",
}
NIVEIS_ALERTA = ["esperado", "atencao", "alerta", "epidemia"]
CORES_ALERTA = ["#9bbf85", "#f2d15c", "#e88b3a", "#c0392b"]
NOMES_ALERTA = ["Esperado", "Atenção", "Alerta", "Epidemia"]


class DenguePainel(models.AbstractModel):
    _name = "dengue.painel"
    _description = "Gerador dos painéis de dengue"

    @api.model
    def opcoes(self):
        """Valores dos filtros do painel."""
        anos = self.env["dengue.indicador"]._read_group(
            [("nivel", "=", "brasil")], ["ano"]
        )
        return {
            "anos": sorted((a for (a,) in anos), reverse=True),
            "locais": [("", "Brasil"), ("CO", "Centro-Oeste"), *SEL_UF],
            "indicadores": list(INDICADORES.items()),
        }

    def _dominio_local(self, local):
        if local == "CO":
            return [("uf", "in", CENTRO_OESTE)]
        return [("uf", "=", local)] if local else []

    def _nome_local(self, local):
        return {"": "Brasil", "CO": "Centro-Oeste"}.get(local, local)

    def _figura(self, figura, titulo, **layout):
        figura.update_layout(
            title=titulo,
            template="plotly_white",
            margin={"l": 60, "r": 20, "t": 60, "b": 40},
            **layout,
        )
        return figura.to_html(
            full_html=True,
            include_plotlyjs="/dengue_vigilancia/plotly.js",
            config={"displaylogo": False, "responsive": True},
            default_height="100%",
        )

    def _vazio(self):
        return (
            "<!DOCTYPE html><meta charset='utf-8'>"
            "<p style='font-family:sans-serif'>Sem dados para este filtro. "
            "Importe os arquivos do SINAN em Dados &gt; Importações.</p>"
        )

    @api.model
    def serie_semanal(self, ano, local=""):
        """Série temporal por semana epidemiológica, de todos os anos."""
        dados = self.env["dengue.agregado"]._read_group(
            [("semana", ">", 0), *self._dominio_local(local)],
            ["ano", "semana"],
            ["casos:sum"],
        )
        if not dados:
            return self._vazio()
        dados = sorted(dados)
        figura = go.Figure(
            go.Scatter(
                x=[f"{a}-SE{s:02d}" for a, s, _n in dados],
                y=[n for _a, _s, n in dados],
                mode="lines",
                name="Casos",
            )
        )
        return self._figura(
            figura,
            f"Casos prováveis por semana epidemiológica - {self._nome_local(local)}",
            xaxis={"rangeslider": {"visible": True}, "nticks": 20},
        )

    @api.model
    def piramide(self, ano, local=""):
        """Pirâmide etária dos casos do ano."""
        dados = self.env["dengue.perfil"]._read_group(
            [("ano", "=", ano), *self._dominio_local(local)],
            ["sexo", "faixa"],
            ["casos:sum"],
        )
        if not dados:
            return self._vazio()
        casos = {(s, f): n for s, f, n in dados}
        homens = [casos.get(("M", f), 0) for f in ROTULOS]
        figura = go.Figure(
            [
                go.Bar(
                    y=ROTULOS,
                    x=[-n for n in homens],
                    customdata=homens,
                    hovertemplate="%{y}: %{customdata}",
                    name="Masculino",
                    orientation="h",
                ),
                go.Bar(
                    y=ROTULOS,
                    x=[casos.get(("F", f), 0) for f in ROTULOS],
                    hovertemplate="%{y}: %{x}",
                    name="Feminino",
                    orientation="h",
                ),
            ]
        )
        return self._figura(
            figura,
            f"Pirâmide etária - {self._nome_local(local)}, {ano} "
            "(homens à esquerda)",
            barmode="relative",
        )

    @api.model
    def alertas(self, ano, local=""):
        """Mapa de calor do nível de alerta por semana (UFs ou municípios)."""
        uf = local if local not in ("", "CO") else None
        dominio = [("ano", "=", ano), ("nivel", "in", NIVEIS_ALERTA)]
        if uf:
            dominio += [("uf", "=", uf), ("municipio_id", "!=", False)]
        else:
            dominio += [("municipio_id", "=", False), *self._dominio_local(local)]
        Alerta = self.env["dengue.alerta"]
        registros = Alerta.search_read(
            dominio, ["name", "semana", "nivel", "casos", "q3"]
        )
        if not registros:
            return self._vazio().replace(
                "Importe os arquivos do SINAN em Dados &gt; Importações.",
                "Calcule os alertas em Análises &gt; Calcular alertas (o cálculo "
                "exige anos anteriores importados).",
            )
        locais = sorted({r["name"] for r in registros}, reverse=True)
        semanas = sorted({r["semana"] for r in registros})
        celulas = {(r["name"], r["semana"]): r for r in registros}

        def matriz(funcao):
            return [
                [
                    funcao(celulas[(nome, s)]) if (nome, s) in celulas else None
                    for s in semanas
                ]
                for nome in locais
            ]

        escala = []
        for i, cor in enumerate(CORES_ALERTA):
            escala += [[i / 4, cor], [(i + 1) / 4, cor]]
        figura = go.Figure(
            go.Heatmap(
                x=semanas,
                y=locais,
                z=matriz(lambda r: NIVEIS_ALERTA.index(r["nivel"])),
                text=matriz(
                    lambda r: f"{NOMES_ALERTA[NIVEIS_ALERTA.index(r['nivel'])]}: "
                    f"{r['casos']} casos (3º quartil "
                    f"{r['q3']:.0f})"
                ),
                hovertemplate="%{y}, SE %{x}<br>%{text}<extra></extra>",
                colorscale=escala,
                zmin=-0.5,
                zmax=3.5,
                colorbar={"tickvals": [0, 1, 2, 3], "ticktext": NOMES_ALERTA},
            )
        )
        return self._figura(
            figura,
            f"Alertas por semana - {self._nome_local(local)}, {ano}",
            xaxis_title="Semana epidemiológica",
        )

    def _valores_mapa(self, ano, local):
        """{codigo IBGE: registro de indicador municipal} e UFs a desenhar."""
        ufs = (
            CENTRO_OESTE
            if local in ("", "CO")
            else [local]
        )  # fmt: skip
        if local == "":
            ufs = [u for u, _ in SEL_UF]
        registros = self.env["dengue.indicador"].search(
            [("ano", "=", ano), ("nivel", "=", "municipio"), ("uf", "in", ufs)]
        )
        return {r.municipio_id.codigo: r for r in registros}, ufs

    @api.model
    def geojson(self, ano, local="CO"):
        """Malha municipal do IBGE com os indicadores (também abre no QGIS)."""
        valores, ufs = self._valores_mapa(ano, local)
        nomes = {
            m["codigo"]: m["name"]
            for m in self.env["dengue.municipio"].search_read(
                [("uf", "in", ufs)], ["codigo", "name"]
            )
        }
        feicoes = []
        for uf in ufs:
            caminho = file_path(f"dengue_vigilancia/data/ref/geo/{uf}.geojson.gz")
            with gzip.open(caminho, "rt") as arquivo:
                for feicao in json.load(arquivo)["features"]:
                    codigo = feicao["properties"]["codarea"]
                    r = valores.get(codigo)
                    feicao["properties"] = {
                        "codigo": codigo,
                        "municipio": nomes.get(codigo, codigo),
                        "uf": uf,
                        "ano": ano,
                        **{c: round(r[c], 3) if r else 0 for c in INDICADORES},
                    }
                    feicoes.append(feicao)
        return {"type": "FeatureCollection", "features": feicoes}

    @api.model
    def mapa(self, ano, local="CO", indicador="incidencia"):
        """Mapa coroplético municipal em Folium."""
        if indicador not in INDICADORES:
            indicador = "incidencia"
        dados = self.geojson(ano, local)
        valores = sorted(
            f["properties"][indicador]
            for f in dados["features"]
            if f["properties"][indicador] > 0
        )
        if not valores:
            return self._vazio()
        # Classes por quantis, para que poucos extremos não achatem o mapa.
        cortes = [valores[int(len(valores) * q)] for q in (0.2, 0.4, 0.6, 0.8)]
        cores = ["#fee5d9", "#fcae91", "#fb6a4a", "#de2d26", "#a50f15"]

        def estilo(feicao):
            v = feicao["properties"][indicador]
            cor = cores[sum(v > c for c in cortes)] if v > 0 else "#e0e0e0"
            return {
                "fillColor": cor,
                "fillOpacity": 0.8,
                "color": "#555",
                "weight": 0.3,
            }

        mapa = folium.Map(location=[-15.5, -52], zoom_start=4, tiles=None)
        # O OpenStreetMap recusa (403) imagens pedidas sem Referer. Proxies como o
        # do GitHub Codespaces enviam "Referrer-Policy: same-origin", que suprime
        # o Referer; a política própria da camada devolve a origem ao servidor.
        folium.TileLayer(
            "OpenStreetMap", referrer_policy="strict-origin-when-cross-origin"
        ).add_to(mapa)
        camada = folium.GeoJson(
            dados,
            style_function=estilo,
            tooltip=folium.GeoJsonTooltip(
                fields=["municipio", "uf", indicador],
                aliases=["Município", "UF", INDICADORES[indicador]],
            ),
        ).add_to(mapa)
        mapa.fit_bounds(camada.get_bounds())
        limites = [
            f"até {cortes[0]:,.1f}",
            *(f"acima de {c:,.1f}" for c in cortes),
        ]
        legenda = "".join(
            f"<div><span style='background:{cor};display:inline-block;width:14px;"
            f"height:14px'></span> {lim}</div>"
            for cor, lim in zip(cores, limites, strict=True)
        )
        mapa.get_root().html.add_child(
            folium.Element(
                "<div style='position:fixed;bottom:20px;left:20px;z-index:999;"
                "background:white;padding:8px;font:12px sans-serif;border:1px solid "
                f"#999'><b>{INDICADORES[indicador]}, {ano}</b>{legenda}</div>"
            )
        )
        return mapa.get_root().render()
