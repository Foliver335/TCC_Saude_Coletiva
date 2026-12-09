import csv
import gzip

from odoo.tools import file_open, file_path

from .models.comum import REGIAO_UF, copiar


def post_init_hook(env):
    carregar_referencias(env)


def carregar_referencias(env):
    """Carrega municípios e população do IBGE (arquivos gerados em data/ref)."""
    Municipio = env["dengue.municipio"]
    if Municipio.search_count([]):
        return
    with file_open("dengue_vigilancia/data/ref/municipios.csv") as f:
        Municipio.create(
            [
                {
                    "codigo": linha["codigo"],
                    "codigo6": linha["codigo"][:6],
                    "name": linha["nome"],
                    "uf": linha["uf"],
                    "regiao": REGIAO_UF[linha["uf"]],
                }
                for linha in csv.DictReader(f)
            ]
        )
    env.flush_all()
    ids = {m["codigo"]: m["id"] for m in Municipio.search_read([], ["codigo"])}
    caminho = file_path("dengue_vigilancia/data/ref/populacao.csv.gz")
    with gzip.open(caminho, "rt", encoding="utf-8") as f:
        copiar(
            env,
            "dengue_populacao",
            ["municipio_id", "ano", "populacao", "fonte"],
            (
                (ids[x["codigo"]], x["ano"], x["populacao"], x["fonte"])
                for x in csv.DictReader(f)
                if x["codigo"] in ids
            ),
        )
