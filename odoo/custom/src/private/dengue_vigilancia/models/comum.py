import csv
import io

from odoo.tools import SQL

UFS = [
    ("RO", "N"), ("AC", "N"), ("AM", "N"), ("RR", "N"), ("PA", "N"), ("AP", "N"),
    ("TO", "N"), ("MA", "NE"), ("PI", "NE"), ("CE", "NE"), ("RN", "NE"),
    ("PB", "NE"), ("PE", "NE"), ("AL", "NE"), ("SE", "NE"), ("BA", "NE"),
    ("MG", "SE"), ("ES", "SE"), ("RJ", "SE"), ("SP", "SE"), ("PR", "S"),
    ("SC", "S"), ("RS", "S"), ("MS", "CO"), ("MT", "CO"), ("GO", "CO"),
    ("DF", "CO"),
]  # fmt: skip
REGIAO_UF = dict(UFS)
SEL_UF = sorted((uf, uf) for uf, _ in UFS)
SEL_REGIAO = [
    ("N", "Norte"),
    ("NE", "Nordeste"),
    ("SE", "Sudeste"),
    ("S", "Sul"),
    ("CO", "Centro-Oeste"),
]


def copiar(env, tabela, colunas, linhas):
    """Carga em massa com COPY. ``tabela`` e ``colunas`` vêm sempre do código."""
    buf = io.StringIO()
    escrever = csv.writer(buf, lineterminator="\n").writerow
    for linha in linhas:
        escrever(["" if v is None else v for v in linha])
        if buf.tell() > 20_000_000:
            _enviar(env, tabela, colunas, buf)
    _enviar(env, tabela, colunas, buf)


def _enviar(env, tabela, colunas, buf):
    if not buf.tell():
        return
    buf.seek(0)
    comando = SQL(
        "COPY %s (%s) FROM STDIN WITH (FORMAT csv)",
        SQL.identifier(tabela),
        SQL(", ").join(SQL.identifier(c) for c in colunas),
    )
    env.cr._obj.copy_expert(comando.code, buf)
    buf.seek(0)
    buf.truncate()
