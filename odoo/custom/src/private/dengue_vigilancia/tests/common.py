import csv
import os
import tempfile

CAMPOS = [
    "DT_NOTIFIC", "SEM_PRI", "DT_SIN_PRI", "NU_IDADE_N", "CS_SEXO", "CS_RACA",
    "CS_ESCOL_N", "SG_UF", "ID_MN_RESI", "ID_MUNICIP", "ID_UNIDADE", "CLASSI_FIN",
    "CRITERIO", "EVOLUCAO", "HOSPITALIZ", "SOROTIPO", "RESUL_PCR_", "DT_PCR",
]  # fmt: skip


def registro(**valores):
    base = {
        "DT_NOTIFIC": "2024-03-04", "SEM_PRI": "202410", "DT_SIN_PRI": "2024-03-03",
        "NU_IDADE_N": "4030", "CS_SEXO": "F", "CS_RACA": "1", "CS_ESCOL_N": "05",
        "SG_UF": "53", "ID_MN_RESI": "530010", "ID_MUNICIP": "530010",
        "ID_UNIDADE": "1", "CLASSI_FIN": "10", "CRITERIO": "1", "EVOLUCAO": "1",
        "HOSPITALIZ": "2", "SOROTIPO": "", "RESUL_PCR_": "4", "DT_PCR": "",
    }  # fmt: skip
    return dict(base, **valores)


# 5 notificações: 1 descartada, 1 duplicada, 1 óbito grave com residência diferente
REGISTROS = [
    registro(RESUL_PCR_="1", DT_PCR="2024-03-05", SOROTIPO="2"),
    registro(RESUL_PCR_="1", DT_PCR="2024-03-05", SOROTIPO="2"),
    registro(
        CLASSI_FIN="12", EVOLUCAO="2", CRITERIO="2", CS_SEXO="M", NU_IDADE_N="4070",
        HOSPITALIZ="1", ID_MUNICIP="520870", ID_UNIDADE="2",
    ),
    registro(CLASSI_FIN="5", ID_UNIDADE="3"),
    registro(SG_UF="52", ID_MN_RESI="520870", ID_MUNICIP="520870", ID_UNIDADE="4"),
]  # fmt: skip


def arquivo_csv(registros):
    descritor, caminho = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(descritor, "w", newline="", encoding="latin-1") as arquivo:
        escritor = csv.DictWriter(arquivo, CAMPOS)
        escritor.writeheader()
        escritor.writerows(registros)
    return caminho
