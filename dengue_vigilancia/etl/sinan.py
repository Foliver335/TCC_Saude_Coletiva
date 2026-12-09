"""ETL dos microdados de dengue do SINAN. Não depende do Odoo (apenas pandas/NumPy).

Definições (as mesmas do TCC):
  provável   = classificação final diferente de 5 (descartado) e 13 (chikungunya)
  confirmado = classificação em {1,2,3,4,10,11,12}
  óbito      = confirmado com evolução 2 (óbito pelo agravo)
  grave      = classificação em {2,3,4,12}; sinais de alarme = 11
  laboratorial = critério 1
  exame realizado = resultado 1, 2 ou 3; oportuno conforme os dias desde os sintomas
"""

import contextlib
import zipfile

import numpy as np
import pandas as pd

UF_CODIGO = {
    11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO", 21: "MA",
    22: "PI", 23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL", 28: "SE", 29: "BA",
    31: "MG", 32: "ES", 33: "RJ", 35: "SP", 41: "PR", 42: "SC", 43: "RS", 50: "MS",
    51: "MT", 52: "GO", 53: "DF",
}  # fmt: skip
FAIXAS = [0, 5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 200]
ROTULOS = ["<5", "5-9", "10-14", "15-19", "20-29", "30-39",
           "40-49", "50-59", "60-69", "70-79", "80+"]  # fmt: skip
# técnica: (resultado, data da coleta, janela oportuna em dias após os sintomas)
EXAMES = {
    "sorologia": ("RESUL_SORO", "DT_SORO", (6, 10_000)),
    "ns1": ("RESUL_NS1", "DT_NS1", (0, 5)),
    "rtpcr": ("RESUL_PCR_", "DT_PCR", (0, 5)),
    "isolamento": ("RESUL_VI_N", "DT_VIRAL", (0, 5)),
    "prnt": ("RESUL_PRNT", "DT_PRNT", None),
    "histopatologia": ("HISTOPA_N", None, None),
    "imunohistoquimica": ("IMUNOH_N", None, None),
}
COMPLETUDE = ["sexo", "raca", "escolaridade", "evolucao", "criterio", "hospitalizacao"]
MEDIDAS = ["casos", "casos_lab", "sinais_alarme", "graves", "obitos",
           "hospitalizados", "curas"]  # fmt: skip
COLUNAS = {
    "DT_NOTIFIC", "DT_SIN_PRI", "SEM_PRI", "NU_IDADE_N", "NU_IDADE", "CS_SEXO",
    "CS_RACA", "CS_ESCOL_N", "CS_ESCOLAR", "SG_UF", "ID_MN_RESI", "ID_MUNICIP",
    "ID_UNIDADE", "CLASSI_FIN", "CON_CLASSI", "CRITERIO", "CON_CRITER", "EVOLUCAO",
    "CON_EVOLUC", "HOSPITALIZ", "SOROTIPO",
} | {c for res, data, _ in EXAMES.values() for c in (res, data) if c}  # fmt: skip


@contextlib.contextmanager
def _blocos(caminho, tamanho):
    """Itera blocos de texto de um .csv, .csv.zip, .dbf ou .parquet."""
    caminho = str(caminho)
    nome = caminho.lower()
    if nome.endswith(".zip"):
        with zipfile.ZipFile(caminho) as z, z.open(z.namelist()[0]) as f:
            yield _ler_csv(f, tamanho)
    elif nome.endswith(".csv"):
        with open(caminho, "rb") as f:
            yield _ler_csv(f, tamanho)
    elif nome.endswith(".parquet"):
        import pyarrow.parquet as pq

        arq = pq.ParquetFile(caminho)
        cols = [c for c in arq.schema.names if c in COLUNAS]
        yield (
            lote.to_pandas().astype("string").astype(object)
            for lote in arq.iter_batches(tamanho, columns=cols)
        )
    elif nome.endswith(".dbf"):
        from dbfread import DBF

        yield _ler_dbf(DBF(caminho, encoding="latin-1"), tamanho)
    else:
        raise ValueError(f"Formato não suportado: {caminho}")


def _ler_csv(arquivo, tamanho):
    return pd.read_csv(
        arquivo,
        usecols=lambda c: c in COLUNAS,
        dtype=str,
        chunksize=tamanho,
        encoding="latin-1",
    )


def _ler_dbf(tabela, tamanho):
    lote = []
    for registro in tabela:
        lote.append(
            {
                k: None if v is None else str(v)
                for k, v in registro.items()
                if k in COLUNAS
            }
        )
        if len(lote) >= tamanho:
            yield pd.DataFrame(lote)
            lote = []
    if lote:
        yield pd.DataFrame(lote)


def _col(ch, *nomes):
    for nome in nomes:
        if nome in ch.columns:
            return ch[nome]
    return pd.Series(np.nan, index=ch.index, dtype=object)


def _num(serie):
    return pd.to_numeric(serie, errors="coerce")


def _data(serie):
    return pd.to_datetime(serie, errors="coerce", format="mixed")


def _idade(ch):
    if "NU_IDADE_N" in ch.columns:  # 4046 = 46 anos; 1/2/3xxx = menos de 1 ano
        s = _num(ch["NU_IDADE_N"])
        unidade, valor = s // 1000, s % 1000
        idade = np.where(
            unidade == 4, valor, np.where(unidade.isin([1, 2, 3]), 0, np.nan)
        )
    else:  # leiaute antigo: A046 = 46 anos; M/D/H = menos de 1 ano
        t = _col(ch, "NU_IDADE").fillna("").astype(str).str.strip()
        unidade, valor = t.str[:1], _num(t.str[1:])
        idade = np.where(
            unidade == "A",
            valor,
            np.where(unidade.isin(["M", "D", "H"]), 0, np.nan),
        )
    idade = pd.Series(idade, index=ch.index)
    return idade.where(idade.between(0, 130))


def _uf(serie):
    sigla = _num(serie).map(UF_CODIGO)
    return sigla.fillna(serie.where(serie.isin(list(UF_CODIGO.values())))).fillna("")


def _municipio(serie):
    """Código IBGE de 6 dígitos; as regiões administrativas do DF viram Brasília."""
    cod = serie.fillna("").astype(str).str.strip().str[:6]
    cod = cod.where(cod.str.fullmatch(r"\d{6}"), "")
    return cod.where(~cod.str.startswith("53"), "530010")


def normalizar(ch, ano):
    """Converte um bloco bruto (qualquer leiaute) em colunas padronizadas."""
    antigo = ano <= 2006
    n = pd.DataFrame(index=ch.index)
    classe = _num(_col(ch, "CLASSI_FIN", "CON_CLASSI"))
    n["classificacao"] = classe
    n["provavel"] = ~classe.isin([5, 13])
    confirmado = classe.isin([1, 2, 3, 4, 10, 11, 12])
    n["criterio"] = _num(_col(ch, "CRITERIO", "CON_CRITER"))
    n["evolucao"] = _num(_col(ch, "EVOLUCAO", "CON_EVOLUC"))
    n["casos"] = 1
    n["casos_lab"] = n["criterio"].eq(1).astype(int)
    n["sinais_alarme"] = classe.eq(11).astype(int)
    n["graves"] = classe.isin([2, 3, 4, 12]).astype(int)
    n["obitos"] = (confirmado & n["evolucao"].eq(2)).astype(int)
    n["hospitalizacao"] = _num(_col(ch, "HOSPITALIZ"))
    n["hospitalizados"] = n["hospitalizacao"].eq(1).astype(int)
    n["curas"] = n["evolucao"].eq(1).astype(int)

    semana = _col(ch, "SEM_PRI").fillna("").astype(str)
    semana = semana.str.replace(r"\.0$", "", regex=True)
    semana = _num(semana.str[:-4] if antigo else semana.str[-2:])
    n["semana"] = semana.where(semana.between(1, 53), 0).fillna(0).astype(int)

    n["uf"] = _uf(_col(ch, "SG_UF"))
    n["municipio"] = _municipio(_col(ch, "ID_MN_RESI"))
    n["municipio_notificacao"] = _municipio(_col(ch, "ID_MUNICIP"))
    n["divergencia"] = (
        n["municipio"].ne("")
        & n["municipio_notificacao"].ne("")
        & n["municipio"].ne(n["municipio_notificacao"])
    )
    sexo = _col(ch, "CS_SEXO").fillna("")
    n["sexo"] = sexo.where(sexo.isin(["M", "F"]), "I")
    n["idade"] = _idade(ch)
    n["raca"] = _num(_col(ch, "CS_RACA"))
    n["escolaridade"] = _num(_col(ch, "CS_ESCOL_N", "CS_ESCOLAR"))
    sorotipo = _num(_col(ch, "SOROTIPO"))
    n["sorotipo"] = sorotipo.where(sorotipo.isin([1, 2, 3, 4]))
    n["data_sintomas"] = _data(_col(ch, "DT_SIN_PRI"))
    n["data_notificacao"] = _data(_col(ch, "DT_NOTIFIC"))
    chave = pd.DataFrame(
        {
            c: _col(ch, c).fillna("").astype(str)
            for c in ("ID_UNIDADE", "DT_NOTIFIC", "DT_SIN_PRI", "ID_MN_RESI")
        }
    )
    chave["idade"] = _col(ch, "NU_IDADE_N", "NU_IDADE").fillna("").astype(str)
    for c in ("sexo", "raca", "escolaridade"):
        chave[c] = n[c].astype(str)
    n["chave"] = pd.util.hash_pandas_object(chave, index=False).astype("uint64")
    return n


def _exames(ch, n):
    """Contagens por técnica. Só para 2007+, quando há codificação uniforme."""
    partes = []
    for tecnica, (res, data, janela) in EXAMES.items():
        if res not in ch.columns:
            continue
        r = _num(ch.loc[n.index, res])
        feito = r.isin([1, 2, 3])
        t = pd.DataFrame({"uf": n["uf"], "tecnica": tecnica}, index=n.index)
        t["realizados"] = feito.astype(int)
        t["positivos"] = r.eq(1).astype(int)
        t["com_data"] = t["ate5"] = t["oportunos"] = 0
        if janela and data in ch.columns:
            dias = (_data(ch.loc[n.index, data]) - n["data_sintomas"]).dt.days
            t["com_data"] = (feito & dias.ge(0)).astype(int)
            t["ate5"] = (feito & dias.between(0, 5)).astype(int)
            t["oportunos"] = (feito & dias.between(*janela)).astype(int)
        partes.append(t.groupby(["uf", "tecnica"]).sum())
    return partes


def _incompletos(n):
    """Campos em branco ou ignorados (código 9; sexo I) por UF."""
    t = pd.DataFrame({"uf": n["uf"]})
    t["sexo"] = n["sexo"].eq("I")
    for c in ("raca", "evolucao", "criterio", "hospitalizacao", "escolaridade"):
        t[c] = n[c].isna() | n[c].eq(9)
    g = t.groupby("uf")
    soma, total = g[COMPLETUDE].sum(), g.size()
    longo = soma.stack().rename("incompletos").rename_axis(["uf", "variavel"])
    longo = longo.reset_index()
    longo["total"] = longo["uf"].map(total)
    return longo.set_index(["uf", "variavel"])


def _somar(partes, chaves):
    if not partes:
        return pd.DataFrame()
    return pd.concat(partes).groupby(level=chaves, dropna=False).sum().reset_index()


def processar(
    caminho,
    ano,
    ufs_notificacao=(),
    excluir_duplicidades=False,
    gravar_notificacoes=None,
    tamanho=200_000,
):
    """Processa um arquivo anual.

    :param ufs_notificacao: UFs cujos registros individuais serão entregues a
        ``gravar_notificacoes`` (recorte piloto).
    :param excluir_duplicidades: remove as possíveis duplicidades (registros com
        mesma unidade, datas, município, idade, sexo, raça e escolaridade).
        Por padrão elas são apenas contadas e sinalizadas.
    :return: dict com DataFrames agregados e os totais do processamento.
    """
    vistos = np.empty(0, dtype="uint64")
    totais = dict.fromkeys(
        ["lidos", "descartados", "provaveis", "obitos", "duplicidades",
         "divergencias", "sem_municipio"], 0
    )  # fmt: skip
    agregados, perfis, sorotipos, exames, completude = [], [], [], [], []
    with _blocos(caminho, tamanho) as blocos:
        for ch in blocos:
            ch = ch.reset_index(drop=True)
            n = normalizar(ch, ano)
            totais["lidos"] += len(n)
            totais["descartados"] += int((~n["provavel"]).sum())
            n = n[n["provavel"]].copy()

            chave = n["chave"].to_numpy()
            n["duplicidade"] = n["chave"].duplicated().to_numpy() | np.isin(
                chave, vistos
            )
            vistos = np.union1d(vistos, chave)
            totais["duplicidades"] += int(n["duplicidade"].sum())
            if excluir_duplicidades:
                n = n[~n["duplicidade"]]

            totais["provaveis"] += len(n)
            totais["obitos"] += int(n["obitos"].sum())
            totais["divergencias"] += int(n["divergencia"].sum())
            totais["sem_municipio"] += int(n["municipio"].eq("").sum())

            n["faixa"] = pd.cut(
                n["idade"], FAIXAS, right=False, labels=ROTULOS
            ).astype(object).fillna("ign")  # fmt: skip
            agregados.append(n.groupby(["uf", "municipio", "semana"])[MEDIDAS].sum())
            perfis.append(
                n.groupby(["uf", "municipio", "sexo", "faixa"])[
                    ["casos", "obitos", "hospitalizados", "curas"]
                ].sum()
            )
            sorotipos.append(
                n.dropna(subset=["sorotipo"])
                .groupby(["uf", "sorotipo"])[["casos"]]
                .sum()
            )
            if ano >= 2007:
                exames += _exames(ch, n)
            completude.append(_incompletos(n))
            if gravar_notificacoes is not None and ufs_notificacao:
                piloto = n[n["uf"].isin(list(ufs_notificacao))]
                if len(piloto):
                    gravar_notificacoes(piloto)
    return {
        "totais": totais,
        "agregado": _somar(agregados, ["uf", "municipio", "semana"]),
        "perfil": _somar(perfis, ["uf", "municipio", "sexo", "faixa"]),
        "sorotipo": _somar(sorotipos, ["uf", "sorotipo"]),
        "exame": _somar(exames, ["uf", "tecnica"]),
        "completude": _somar(completude, ["uf", "variavel"]),
    }
