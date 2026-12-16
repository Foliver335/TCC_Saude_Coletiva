import logging
import os
import tempfile
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from ..etl import sinan
from .comum import REGIAO_UF, copiar

_logger = logging.getLogger(__name__)

URL_SINAN = (
    "https://s3.sa-east-1.amazonaws.com/ckan.saude.gov.br/SINAN/Dengue/csv/"
    "DENGBR{:02d}.csv.zip"
)
TABELAS = [
    "dengue_agregado",
    "dengue_perfil",
    "dengue_sorotipo",
    "dengue_exame",
    "dengue_qualidade",
    "dengue_notificacao",
]
EXTENSOES = (".zip", ".csv", ".dbf", ".parquet")


class DengueImportacao(models.Model):
    _name = "dengue.importacao"
    _description = "Importação anual do SINAN"
    _order = "ano desc"
    _rec_name = "ano"

    ano = fields.Integer(required=True, aggregator=None)
    arquivo = fields.Binary(
        "Enviar arquivo",
        attachment=True,
        help="Arquivo .csv.zip, .csv, .dbf ou .parquet enviado pelo navegador. "
        "Tem prioridade sobre o campo Arquivo ou URL.",
    )
    arquivo_nome = fields.Char("Nome do arquivo")
    origem = fields.Char(
        "Arquivo ou URL",
        help="Caminho no servidor ou URL de um .csv.zip, .csv, .dbf ou .parquet. "
        "Vazio: arquivo anual do OpenDataSUS.",
    )
    ufs_piloto = fields.Char(
        "UFs com registros individuais",
        default="DF,GO,MT,MS",
        help="Siglas separadas por vírgula. As demais UFs ficam só agregadas.",
    )
    excluir_duplicidades = fields.Boolean(
        "Excluir possíveis duplicidades",
        help="Desmarcado: apenas conta e sinaliza.",
    )
    atualizar_periodicamente = fields.Boolean("Atualizar toda semana")
    state = fields.Selection(
        [
            ("rascunho", "Rascunho"),
            ("fila", "Na fila"),
            ("concluida", "Concluída"),
            ("erro", "Erro"),
        ],
        "Situação",
        default="rascunho",
        readonly=True,
    )
    executada_em = fields.Datetime(readonly=True)
    duracao = fields.Float("Duração (s)", readonly=True, aggregator=None)
    lidos = fields.Integer("Registros lidos", readonly=True)
    descartados = fields.Integer(readonly=True)
    provaveis = fields.Integer("Casos prováveis", readonly=True)
    obitos = fields.Integer("Óbitos", readonly=True)
    duplicidades = fields.Integer("Possíveis duplicidades", readonly=True)
    divergencias = fields.Integer("Residência ≠ notificação", readonly=True)
    sem_municipio = fields.Integer("Sem município de residência", readonly=True)
    mensagem = fields.Text(readonly=True)

    _sql_constraints = [("ano_unico", "unique(ano)", "Já há importação deste ano.")]

    def action_enfileirar(self):
        self.write({"state": "fila", "mensagem": False})
        self.env.ref("dengue_vigilancia.cron_importacao")._trigger()

    def action_importar_agora(self):
        for registro in self:
            registro._importar()

    @api.model
    def _cron_fila(self):
        registro = self.search([("state", "=", "fila")], order="ano", limit=1)
        if not registro:
            return
        try:
            with self.env.cr.savepoint():
                registro._importar()
        except Exception as erro:
            _logger.exception("Falha ao importar dengue %s", registro.ano)
            registro.write({"state": "erro", "mensagem": str(erro)})
        if self.search_count([("state", "=", "fila")]):
            self.env.ref("dengue_vigilancia.cron_importacao")._trigger()

    @api.model
    def _cron_atualizar(self):
        self.search([("atualizar_periodicamente", "=", True)]).action_enfileirar()

    def _baixar(self, url, pasta):
        destino = os.path.join(pasta, url.rsplit("/", 1)[-1])
        # Repete falhas de conexão: o S3 alterna IPs a cada consulta de DNS, e
        # redes com lista de permissões por IP recusam parte deles.
        sessao = requests.Session()
        sessao.mount(
            "https://",
            HTTPAdapter(max_retries=Retry(connect=8, read=2, backoff_factor=0.5)),
        )
        try:
            with sessao.get(url, stream=True, timeout=600) as resposta:
                resposta.raise_for_status()
                with open(destino, "wb") as f:
                    for pedaco in resposta.iter_content(1 << 20):
                        f.write(pedaco)
        except requests.RequestException as erro:
            raise UserError(
                self.env._(
                    "Não foi possível baixar %(url)s: %(erro)s\n"
                    "Libere o endereço na rede do servidor ou envie o "
                    "arquivo no campo Enviar arquivo.",
                    url=url,
                    erro=erro,
                )
            ) from erro
        return destino

    def _arquivo_enviado(self, pasta):
        """Expõe o arquivo enviado na pasta temporária, com o nome original.

        O leitor escolhe o formato pela extensão, e o anexo no filestore não
        tem extensão; por isso o arquivo é ligado (ou copiado) com o nome do
        envio, sem carregar o conteúdo na memória.
        """
        nome = os.path.basename(self.arquivo_nome or "")
        if not nome.lower().endswith(EXTENSOES):
            raise UserError(
                self.env._(
                    "Formato não suportado: %s. Envie .csv.zip, .csv, .dbf ou "
                    ".parquet.",
                    nome or "?",
                )
            )
        anexo = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_field", "=", "arquivo"),
                    ("res_id", "=", self.id),
                ],
                limit=1,
            )
        )
        destino = os.path.join(pasta, nome)
        if anexo.store_fname:
            os.symlink(anexo._full_path(anexo.store_fname), destino)
        else:
            with open(destino, "wb") as f:
                f.write(anexo.raw)
        return destino

    def _importar(self):
        self.ensure_one()
        if not 2000 <= self.ano <= 2099:
            raise UserError(self.env._("Ano inválido: %s", self.ano))
        inicio = time.monotonic()
        self.env.flush_all()
        municipios = {
            m["codigo6"]: m["id"]
            for m in self.env["dengue.municipio"].search_read([], ["codigo6"])
        }
        ufs = {u.strip().upper() for u in (self.ufs_piloto or "").split(",") if u}
        for tabela in TABELAS:  # reimportar substitui o ano inteiro
            self.env.cr.execute(
                SQL("DELETE FROM %s WHERE ano = %s", SQL.identifier(tabela), self.ano)
            )

        with tempfile.TemporaryDirectory() as pasta:
            origem = self.origem or URL_SINAN.format(self.ano % 100)
            if self.arquivo:
                origem = self._arquivo_enviado(pasta)
            elif origem.startswith(("http://", "https://")):
                origem = self._baixar(origem, pasta)
            elif not os.path.isfile(origem):
                raise UserError(self.env._("Arquivo não encontrado: %s", origem))
            resultado = sinan.processar(
                origem,
                self.ano,
                ufs_notificacao=ufs,
                excluir_duplicidades=self.excluir_duplicidades,
                gravar_notificacoes=lambda df: self._gravar_notificacoes(
                    df, municipios
                ),
            )
        if not resultado["totais"]["lidos"]:
            # O erro desfaz a transação, inclusive a exclusão dos dados do ano.
            raise UserError(
                self.env._(
                    "Nenhum registro do SINAN foi lido. O arquivo precisa ter os "
                    "microdados originais do SINAN (colunas DT_NOTIFIC, "
                    "CLASSI_FIN, ID_MN_RESI etc., separadas por vírgula), como os "
                    "arquivos DENGBRaa.csv.zip do OpenDataSUS. Tabelas já "
                    "agregadas por município e semana não são aceitas."
                )
            )
        self._gravar_agregados(resultado, municipios)
        self.env["dengue.indicador"].recalcular([self.ano])
        self.write(
            dict(
                resultado["totais"],
                state="concluida",
                executada_em=fields.Datetime.now(),
                duracao=time.monotonic() - inicio,
                mensagem=False,
            )
        )
        self.env["dengue.agregado"].invalidate_model()

    def _gravar_notificacoes(self, df, municipios):
        def inteiro(v):
            return None if v != v else int(v)

        def texto(v, validos):
            return str(int(v)) if v == v and str(int(v)) in validos else None

        def data(v):
            return None if v is None or v != v else v.date().isoformat()

        modelo = self.env["dengue.notificacao"]
        classes = dict(modelo._fields["classificacao"].selection)
        colunas = [
            "ano", "semana", "data_notificacao", "data_sintomas", "uf",
            "municipio_id", "municipio_notificacao_id", "divergencia",
            "duplicidade", "sexo", "idade", "faixa", "classificacao", "criterio",
            "evolucao", "hospitalizado", "grave", "obito", "sorotipo",
        ]  # fmt: skip
        copiar(
            self.env,
            "dengue_notificacao",
            colunas,
            (
                (
                    self.ano,
                    r.semana,
                    data(r.data_notificacao),
                    data(r.data_sintomas),
                    r.uf,
                    municipios.get(r.municipio),
                    municipios.get(r.municipio_notificacao),
                    r.divergencia,
                    r.duplicidade,
                    r.sexo,
                    inteiro(r.idade),
                    r.faixa,
                    texto(r.classificacao, classes),
                    texto(r.criterio, "123"),
                    texto(r.evolucao, "12349"),
                    bool(r.hospitalizados),
                    bool(r.graves),
                    bool(r.obitos),
                    texto(r.sorotipo, "1234"),
                )
                for r in df.itertuples(index=False)
            ),
        )

    def _gravar_agregados(self, resultado, municipios):
        destinos = {
            "agregado": ("dengue_agregado", ["semana", *sinan.MEDIDAS]),
            "perfil": (
                "dengue_perfil",
                ["sexo", "faixa", "casos", "obitos", "hospitalizados", "curas"],
            ),
            "sorotipo": ("dengue_sorotipo", ["sorotipo", "casos"]),
            "exame": (
                "dengue_exame",
                ["tecnica", "realizados", "positivos", "com_data", "ate5",
                 "oportunos"],
            ),
            "completude": ("dengue_qualidade", ["variavel", "total", "incompletos"]),
        }  # fmt: skip
        for chave, (tabela, campos) in destinos.items():
            df = resultado[chave]
            if df.empty:
                continue
            if "sorotipo" in campos:
                df = df.assign(sorotipo=df["sorotipo"].astype(int))
            com_municipio = "municipio" in df.columns
            colunas = ["ano", "uf", "regiao", *campos]
            if com_municipio:
                colunas.append("municipio_id")
            registros = df.to_dict("records")
            copiar(
                self.env,
                tabela,
                colunas,
                (
                    [
                        self.ano,
                        r["uf"] or None,
                        REGIAO_UF.get(r["uf"]),
                        *(r[c] for c in campos),
                        *([municipios.get(r["municipio"])] if com_municipio else []),
                    ]
                    for r in registros
                ),
            )
