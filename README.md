# Claude AI Trading Terminal

Terminal local, em português, para analisar ações da B3 com dados oficiais.

## Onde estamos

| Etapa | Conteúdo | Situação |
|---|---|---|
| 1A | Ranking Peter Lynch (setores → empresas → cálculo) e indicadores | Pronta |
| **1B** | Demais estratégias, votos e teste histórico | **Esta versão** |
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

## Estratégias e votos

| Voto | Aprova quando | Não se aplica a |
|---|---|---|
| Lynch | PEG ≤ 1,5 e nota ≥ 60 | — |
| Fórmula Mágica (Greenblatt) | entre os 30% melhores em lucro operacional sobre preço e sobre capital | financeiras, elétricas |
| F-Score (Piotroski) | 7 de 9 sinais | financeiras |
| Qualidade | 30% maiores em caixa livre sobre ativos (na falta, lucro operacional) | financeiras |
| Momentum | 30% maiores retornos em 12 meses | — |
| Baixa volatilidade | 30% que menos oscilam em 12 meses | — |

A compra só passa com **Lynch e pelo menos 4 votos**. "SEM DADO" não conta. Como três votos não se
aplicam a bancos e seguradoras, **eles nunca passam** com essa regra. O freio de mercado (BOVA11
abaixo da média de 10 meses) e o veto do setor impedem compras novas.

## Teste histórico

```sh
.venv/bin/python -m terminal.testar     # Windows: .venv\Scripts\python -m terminal.testar
```

Baixa os arquivos desde 2015 (a pasta `dados/` chega a uns 800 MB) e levou 4 minutos no servidor de
desenvolvimento. O resultado aparece em **Teste histórico**.

Rodada de 26/12/2026, de abril de 2019 a dezembro de 2026, com 0,2% de custo por operação:

| | Todo o período | Até 2023 | 2024 em diante |
|---|---|---|---|
| Regra completa, sem sinal técnico (ao ano) | 9,6% | 13,1% | 5,2% |
| BOVA11 (ao ano) | 7,9% | 7,7% | 8,6% |

**Não há prova de que as regras batam o índice:** a vantagem aparece até 2023 e some depois. A maior
queda foi parecida (cerca de 46%). As entradas por tendência ou cruzamento de médias pioraram o
retorno, o freio de mercado também, e o veto do setor quase não mudou. Os parâmetros foram fixados
antes da rodada; ajustá-los agora para melhorar o número invalidaria o teste.

Como o teste evita olhar o futuro: cada balanço só vale depois de entregue à CVM; a ordem sai no
pregão seguinte ao sinal; o indicador só conta depois do prazo de divulgação (estimado em
`catalogo.toml`).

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

Do teste histórico:

- Não soma dividendos às ações (o BOVA11 os inclui), e dinheiro parado rende zero.
- Desdobramentos e grupamentos são deduzidos do salto de preço nos dias marcados pela B3; quando a
  proporção não é clara, o dia não conta como ganho nem perda. Cisões não são ajustadas.
- Ação que parou de ser negociada fica no último preço, o que é otimista para quem quebrou.
- Reapresentações e revisões de indicadores entram na versão atual, não na da época.
- Usa o lucro anual (a tela de hoje usa os últimos doze meses) e não testa o sinal de 60 minutos.
- São cerca de 7 a 23 ações por revisão: amostra pequena.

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

- [ ] Em **2. Empresa**, os seis votos aparecem.
- [ ] Depois de `python -m terminal.testar`, **Teste histórico** mostra a tabela e o gráfico.

- [ ] A faixa "ETAPA 1B — somente análise" aparece.
- [ ] "Balanços baixados em" e "Preços da B3 até" têm datas recentes.
- [ ] Em **2. Empresa**, abra uma empresa que você conhece e compare lucro e dívida com o balanço dela.
- [ ] Em **Indicadores**, a coluna "Situação" mostra o que falhou ou venceu.
