# Claude AI Trading Terminal

Terminal local, em português, para analisar ações da B3 com dados oficiais.

## Onde estamos

| Etapa | Conteúdo | Situação |
|---|---|---|
| **1A** | Ranking Peter Lynch (setores → empresas → cálculo) e indicadores | **Esta versão** |
| 1B | Demais estratégias, votos e teste histórico | Não iniciada |
| 2 | MetaTrader 5 somente leitura e um mês de observação | Não iniciada |
| 3 | Ordens reais com limites | Não iniciada |

Nesta versão **não existe código de envio de ordens**, conexão com corretora nem uso de IA.

## Instalar e abrir

Precisa de Python 3.11 ou mais novo (testado com 3.13).

Windows (PowerShell ou Prompt), ou dois cliques em `iniciar.bat`:

```bat
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m terminal.atualizar
.venv\Scripts\python -m streamlit run app.py
```

macOS e Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m terminal.atualizar
.venv/bin/python -m streamlit run app.py
```

O app abre em <http://localhost:8501> e só aceita acesso do próprio computador.
O Windows e o macOS **ainda não foram testados**; os testes rodaram em Linux.

## Dados (todos oficiais e sem chave)

- **CVM**: balanços anuais e trimestrais, cadastro e códigos de negociação.
- **B3**: arquivo anual de cotações (COTAHIST), preço de fechamento sem ajuste.
- **BCB, IBGE, ONS, ANP, MDIC**: indicadores.

A atualização baixa algumas centenas de MB para a pasta `dados/` (fora do Git). Arquivos com
menos de 24 horas não são baixados de novo. Sem dados, o app mostra telas vazias; não há exemplos.

## Como a nota é calculada

| Critério | Peso | Regra |
|---|---|---|
| Constância do lucro | 25 | anos com lucro e anos em alta (até 6) |
| Crescimento | 15 | crescimento anual composto do lucro; acima de 50% vale metade |
| PEG | 35 | P/L ÷ crescimento; cheio até 1, zero a partir de 2 |
| Dívida ÷ patrimônio | 20 | não se aplica a bancos e seguradoras |
| Estoques × vendas | 5 | quando há estoques |

A nota é a fração dos pontos **possíveis para aquela empresa**. Aprova com PEG ≤ 1,5 e nota ≥ 60.
Limites em `configuracao.exemplo.toml`. O ranking por setor (nota mediana) é uma adaptação deste app.

**Vento do setor:** cada indicador ligado ao setor vota a favor, contra ou neutro pela tendência
recente. "Contra" exige mais da metade dos válidos, com no mínimo 3. As ligações estão em
`terminal/indicadores/catalogo.toml` e são hipóteses.

## Limitações

- O crescimento é o do lucro total, não por ação: emissões e recompras distorcem.
- O PEG não inclui dividendos; a categoria "ativos ocultos" de Lynch não é detectada.
- O preço não é ajustado por proventos ou desdobramentos e não é em tempo real.
- A quantidade de ações é a última publicada; um desdobramento posterior distorce o P/L.
- Units (final 11) ficam sem preço quando não há ação ON ou PN negociada.
- Algumas empresas ficam sem nota porque a quantidade de ações não pôde ser conferida.
- Holdings sem setor principal não entram no ranking.
- Lucro igual a zero exato é tratado como não preenchido.
- Indicadores ainda sem coleta: IF.data, ANEEL, ANS, ANAC, safra e financiamento imobiliário.
  Sem fonte utilizável: Anatel, SUSEP e incentivos fiscais por empresa.

## Testes

```sh
.venv/bin/python -m pytest testes
```

Usam somente registros reais: recortes da CVM e respostas gravadas do BCB, IBGE e MDIC em `testes/dados/`.
Alguns testes retiram ou repartem registros para reproduzir casos de borda. Os testes de preço precisam
de linhas reais da B3, que ficam fora do Git; sem elas são pulados:

```sh
.venv/bin/python -m terminal.atualizar
.venv/bin/python testes/baixar_gravacoes.py --b3
```

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| Sem preços da B3 | A B3 às vezes recusa o download. Abra <https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A2026.ZIP> no navegador (troque o ano) e salve em `dados/b3/` |
| Um indicador aparece INDISPONÍVEL | A fonte falhou nesta tentativa; atualize mais tarde |
| `py` não é reconhecido | Reinstale o Python marcando "Add python.exe to PATH" |
| Porta 8501 ocupada | `streamlit run app.py --server.port 8502` |
| Erro ao instalar pacotes | Confira `python --version` (3.11+) e a internet |

## Primeira execução: conferir

- [ ] A faixa "ETAPA 1A — somente análise" aparece.
- [ ] "Balanços baixados em" e "Preços da B3 até" têm datas recentes.
- [ ] Em **2. Empresa**, abra uma empresa que você conhece e compare lucro e dívida com o balanço dela.
- [ ] Em **Indicadores**, a coluna "Situação" mostra o que falhou ou venceu.
