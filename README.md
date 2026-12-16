# Dengue - Vigilância Epidemiológica (Odoo 18 Community)

Módulo do Odoo 18 Community que organiza e analisa os dados de dengue no Brasil. Ele
importa os microdados do SINAN, calcula indicadores epidemiológicos, mostra painéis,
gera alertas e permite conferir os resultados com outras fontes. Foi desenvolvido como
prova de conceito do trabalho de conclusão de curso "Tecnologias Open Source na análise
epidemiológica da dengue no Brasil, de 2000 a 2025: prova de conceito com o ERP Odoo no
apoio à vigilância em saúde" (Universidade de Brasília, Saúde Coletiva).

## Para que serve

A vigilância da dengue depende de bases públicas grandes, com leiautes diferentes ao
longo dos anos e rotinas manuais de download, limpeza e consolidação. O módulo
automatiza essa rotina dentro de um sistema de gestão que o serviço já pode usar.

Ele faz seis coisas:

1. **Importa** os arquivos anuais de notificação do SINAN (2000 em diante), em CSV, DBF
   ou Parquet, ou baixa o arquivo do OpenDataSUS.
2. **Padroniza** os dois leiautes do SINAN (até 2006 e a partir de 2007) em um único
   formato e sinaliza as inconsistências.
3. **Calcula** casos prováveis, óbitos, casos graves, confirmação laboratorial,
   incidência, mortalidade e letalidade, por país, UF, município e semana
   epidemiológica.
4. **Mostra** quatro painéis: série semanal, mapa municipal, pirâmide etária e alertas.
5. **Compara** os resultados com o InfoDengue (Fiocruz) e incorpora óbitos (SIM) e
   internações (SIH) exportados do TabNet.
6. **Avalia a usabilidade** do próprio módulo com o instrumento da ISO 9241-11.

Não é um sistema de notificação, não recebe fichas individuais novas e não substitui a
avaliação da vigilância local. Os alertas são critérios de apoio.

## Desenvolvedor responsável

**Felipe Fause de Oliveira Cunha**, autor do módulo e do trabalho de conclusão de curso,
com a **Saucotech Solutions** (campo `author` do `__manifest__.py`). Versão
`18.0.1.0.0`. Licença LGPL-3.

## Requisitos

- Odoo 18 Community, com PostgreSQL.
- Python: `pandas`, `numpy`, `plotly`, `folium` e `requests`. Para ler arquivos DBF e
  Parquet, `dbfread` e `pyarrow`.
- Em projetos Doodba, declare os pacotes em `odoo/custom/dependencies/pip.txt` e rode
  `invoke img-build`.
- O mapa de fundo usa o OpenStreetMap e precisa de internet no navegador.

## Instalação

```bash
invoke install --modules dengue_vigilancia
```

Na instalação são carregados 5.571 municípios e a população de 2000 a 2026 (IBGE). Para
regenerar esses arquivos: `python3 tools/gerar_referencias.py`.

### Perfis de acesso

| Perfil       | O que pode fazer                                                        |
| ------------ | ----------------------------------------------------------------------- |
| **Consulta** | Abrir painéis, análises, registros, completude e fontes complementares. |
| **Gestor**   | Tudo do perfil Consulta, mais importar dados e aplicar a usabilidade.   |

O administrador já recebe o perfil Gestor. Para dar acesso a outra pessoa, marque o
perfil em Configurações > Usuários, na categoria "Vigilância da dengue".

## Como usar

### 1. Importar os microdados do SINAN

Menu **Dengue > Dados > Importações** (perfil Gestor).

1. Clique em Novo e informe o **ano**.
2. Deixe "Arquivo ou URL" vazio para baixar o arquivo anual do OpenDataSUS, ou informe o
   caminho de um arquivo local. São aceitos `.csv.zip`, `.csv`, `.dbf` e `.parquet`.
3. Se quiser, ajuste as **UFs do recorte piloto** (padrão: DF, GO, MT e MS) e marque a
   exclusão de duplicidades.
4. Clique em **Importar em segundo plano**. O botão de importação imediata serve para
   arquivos pequenos.
5. Acompanhe o estado e o resultado no próprio registro: registros lidos, casos
   prováveis, óbitos, possíveis duplicidades, divergências entre município de residência
   e de notificação, e registros sem município.

Reimportar um ano substitui os dados dele. A opção **Atualizar toda semana** refaz a
importação pela ação agendada.

Duas ações agendadas são instaladas: a fila de importação roda uma vez por dia, e a
atualização periódica roda uma vez por semana.

Em ambientes com saída de rede restrita (Doodba de desenvolvimento), libere
`s3.sa-east-1.amazonaws.com` e `info.dengue.mat.br` em `ALLOWED_HOSTS` no `devel.yaml`,
ou informe um arquivo local.

### 2. Ver os painéis

Menu **Dengue > Painéis**.

- **Série semanal:** casos por semana epidemiológica, com comparação entre anos.
- **Mapa municipal (Folium):** incidência por município. O filtro de local aceita
  Brasil, Centro-Oeste ou uma UF, e o padrão é o Centro-Oeste. Para o Brasil inteiro, o
  mapa desenha os 5.570 municípios e leva em torno de 12 segundos. O GeoJSON pode ser
  baixado para conferir no QGIS.
- **Pirâmide etária:** casos por faixa etária e sexo.
- **Alertas:** situação por UF ou município e semana.

### 3. Consultar análises e registros

- **Dengue > Análises:** indicadores, série semanal, alertas, perfil, exames
  laboratoriais e sorotipos.
- **Dengue > Registros:** notificações, casos graves, óbitos e municípios. Registros
  individuais são gravados só para as UFs do recorte piloto. As demais UFs ficam
  agregadas por município e semana.

Os indicadores usam as definições abaixo.

| Termo                    | Regra                                                              |
| ------------------------ | ------------------------------------------------------------------ |
| Caso provável            | classificação final diferente de 5 (descartado) e 13 (chikungunya) |
| Óbito                    | caso confirmado com evolução 2                                     |
| Caso grave               | classificação 2, 3, 4 ou 12                                        |
| Confirmação laboratorial | critério 1                                                         |
| Incidência e mortalidade | por 100 mil habitantes (população do IBGE)                         |
| Letalidade               | óbitos sobre casos prováveis                                       |

### 4. Verificar a qualidade dos dados

Menu **Dengue > Dados > Completude dos campos** mostra a completude de cada variável.

Tratamento de inconsistências na importação:

- Os dois leiautes do SINAN são convertidos para o mesmo formato.
- As regiões administrativas do DF são reunidas em Brasília.
- Possíveis duplicidades (mesma unidade, datas, município, idade, sexo, raça e
  escolaridade) são contadas e sinalizadas. A exclusão é opcional. Os arquivos são
  anonimizados, então não é possível confirmar que se trata da mesma pessoa.
- A divergência entre município de residência e de notificação é sinalizada. As análises
  usam a residência.
- Exames são analisados a partir de 2007, porque o leiaute anterior usa outra
  codificação.

### 5. Alertas

Calculados no assistente **Dados > Fontes complementares e alertas**, escolhendo o tipo
"alerta", o ano e, se quiser, a UF. Para cada UF ou município e semana:

- **Diagrama de controle:** casos comparados à mediana e ao 3º quartil da mesma semana
  nos cinco anos anteriores.
- **`epidemia`:** casos acima do 3º quartil e incidência em quatro semanas maior que 300
  por 100 mil.

São critérios de apoio. Não foram validados contra um padrão externo.

### 6. Fontes complementares

No mesmo assistente:

- **InfoDengue:** baixe pela API ou envie um CSV. O módulo compara semana a semana com o
  SINAN. No estudo, a correlação semanal em quatro capitais ficou entre 0,975 e 0,999.
- **SIM e SIH:** no TabNet, gere a tabela com Linha = Município e Coluna = Ano, exporte
  como CSV separado por `;` e envie no assistente. Esse caminho foi testado só com
  amostra mínima.

### 7. Avaliação de usabilidade (ISO 9241-11)

Menu **Dengue > Usabilidade** (perfil Gestor): sessões com seis tarefas com cronômetro,
dez afirmações em escala Likert e três perguntas abertas.

- Identifique os participantes apenas por código.
- Antes de aplicar com pessoas, resolva com o orientador a necessidade de apreciação por
  CEP/Conep. No estudo original, o instrumento **não foi aplicado**.

## Limites conhecidos

- A série vai de 2000 a 2025 no estudo. O ano corrente fica incompleto.
- O download direto do OpenDataSUS e a atualização semanal foram implementados, mas não
  exercitados no ambiente do estudo, por falta de acesso à rede.
- SIM e SIH só foram testados com amostra mínima.
- A população de 2007 é interpolada pelo módulo, e o estudo usa a Contagem do IBGE. A
  incidência nacional de 2007 difere (266,0 contra 272,1).
- O arquivo de 2015 do OpenDataSUS mudou depois do protótipo (1.623.172 casos prováveis
  e 968 óbitos).
- Os critérios de alerta não têm validação externa.

## Estrutura do módulo

```
dengue_vigilancia/
  etl/sinan.py        leitura e padronização dos microdados
  models/             17 modelos (notificação, agregado, indicador, alerta, etc.)
  wizard/             importação de arquivo, InfoDengue, SIM/SIH e alertas
  views/              listas, formulários, pivôs e menus
  static/src/painel/  painéis em OWL (Plotly e Folium)
  data/ref/           municípios, população e malhas do IBGE
  tools/              gerar_referencias.py
  tests/              16 testes automatizados
  security/           perfis Consulta e Gestor
```

## Testes

```bash
invoke test --modules dengue_vigilancia
```

## Fontes de dados e licença

Código sob LGPL-3. Dados: Ministério da Saúde (SINAN, SIM e SIH), IBGE e InfoDengue
(Fiocruz). Os arquivos do SINAN são públicos e anonimizados. O módulo não coleta dados
pessoais.

## utilização

acesse pelo link
https://crispy-adventure-v5r4w59vrwx3xrwq-18069.app.github.dev/web/login?db=tcc usuario:
admin senha = admin

[![Doodba deployment](https://img.shields.io/badge/deployment-doodba-informational)](https://github.com/Tecnativa/doodba)
[![Last template update](https://img.shields.io/badge/last%20template%20update-v10.1.1-informational)](https://github.com/Tecnativa/doodba-copier-template/tree/v10.1.1)
[![Odoo](https://img.shields.io/badge/odoo-v18.0-a3478a)](https://github.com/odoo/odoo/tree/18.0)
[![LGPL-3.0-or-later license](https://img.shields.io/badge/license-LGPL--3.0--or--later-success})](LICENSE)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit&logoColor=white)](https://pre-commit.com/)

# myproject-odoo-tcc - a Doodba deployment

This project is a Doodba scaffolding. Check upstream docs on the matter:

- [General Doodba docs](https://github.com/Tecnativa/doodba).
- [Doodba copier template docs](https://github.com/Tecnativa/doodba-copier-template)
- [Doodba QA docs](https://github.com/Tecnativa/doodba-qa)

# Credits

This project is maintained by: myprojecttcc
