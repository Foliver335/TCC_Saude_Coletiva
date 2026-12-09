"""Gera os arquivos de referência do módulo a partir das APIs públicas do IBGE.

Uso (fora do Odoo): python3 tools/gerar_referencias.py
Saídas: data/ref/municipios.csv, data/ref/populacao.csv.gz, data/ref/geo/<UF>.geojson.gz
Anos sem estimativa publicada (ex.: 2007, 2023) são obtidos por interpolação linear
e marcados com fonte "interpolacao".
"""

import csv
import gzip
import json
import logging
import urllib.request
from pathlib import Path

REF = Path(__file__).resolve().parent.parent / "data" / "ref"
ANOS = range(2000, 2027)
_logger = logging.getLogger(__name__)


def baixar(url):
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        dados = resp.read()
    if dados[:2] == b"\x1f\x8b":
        dados = gzip.decompress(dados)
    return json.loads(dados)


def sidra(consulta):
    """Devolve {(codigo_municipio_7, ano): populacao} de uma consulta SIDRA."""
    linhas = baixar("https://apisidra.ibge.gov.br/values/" + consulta)[1:]
    saida = {}
    for linha in linhas:
        if not linha["V"].isdigit():
            continue
        ano = next(
            linha[k]
            for k in ("D2C", "D3C", "D4C")
            if linha.get(k, "").isdigit() and 1990 < int(linha[k]) < 2100
        )
        saida[(linha["D1C"], int(ano))] = int(linha["V"])
    return saida


def municipios():
    itens = baixar("https://servicodados.ibge.gov.br/api/v1/localidades/municipios")
    saida = []
    for m in itens:
        micro = m.get("microrregiao")
        uf = (
            micro["mesorregiao"]["UF"]
            if micro
            else m["regiao-imediata"]["regiao-intermediaria"]["UF"]
        )
        saida.append((str(m["id"]), m["nome"], uf["sigla"], str(uf["id"])))
    return sorted(saida)


def populacao(codigos):
    pop, fonte = {}, {}
    consultas = [
        ("censo", "t/202/n6/all/v/93/p/2000,2010/c2/0/c1/0"),
        ("censo", "t/4709/n6/all/v/93/p/2022"),
    ]
    consultas += [
        ("estimativa", f"t/6579/n6/all/v/9324/p/{ano}")
        for ano in [*range(2001, 2007), 2008, 2009, *range(2011, 2022), 2024, 2025]
    ]
    for nome, consulta in consultas:
        _logger.info(consulta)
        for chave, valor in sidra(consulta).items():
            pop[chave], fonte[chave] = valor, nome
    for cod in codigos:
        conhecidos = sorted(a for a in ANOS if (cod, a) in pop)
        if not conhecidos:
            continue
        for ano in ANOS:
            if (cod, ano) in pop:
                continue
            antes = [a for a in conhecidos if a < ano]
            depois = [a for a in conhecidos if a > ano]
            if antes and depois:
                a0, a1 = antes[-1], depois[0]
                v0, v1 = pop[(cod, a0)], pop[(cod, a1)]
                pop[(cod, ano)] = round(v0 + (v1 - v0) * (ano - a0) / (a1 - a0))
                fonte[(cod, ano)] = "interpolacao"
            elif antes:
                pop[(cod, ano)] = pop[(cod, antes[-1])]
                fonte[(cod, ano)] = "repetido"
    return pop, fonte


def main():
    (REF / "geo").mkdir(parents=True, exist_ok=True)
    lista = municipios()
    with open(REF / "municipios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["codigo", "nome", "uf", "uf_codigo"])
        w.writerows(lista)
    pop, fonte = populacao([m[0] for m in lista])
    with gzip.open(REF / "populacao.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["codigo", "ano", "populacao", "fonte"])
        for chave in sorted(pop):
            w.writerow([*chave, pop[chave], fonte[chave]])
    for sigla, codigo in sorted({(m[2], m[3]) for m in lista}):
        geo = baixar(
            f"https://servicodados.ibge.gov.br/api/v3/malhas/estados/{codigo}"
            "?formato=application/vnd.geo%2Bjson&intrarregiao=municipio&qualidade=minima"
        )
        with gzip.open(REF / "geo" / f"{sigla}.geojson.gz", "wt") as f:
            json.dump(geo, f, separators=(",", ":"))
    _logger.info("%s municípios; %s linhas de população", len(lista), len(pop))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
