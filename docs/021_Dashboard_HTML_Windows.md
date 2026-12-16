# Script 021 (bônus) — Dashboard HTML do relatório consolidado do Windows

Episódio extra da série em Python. O Script 021 reaproveita as seções do [Script 020](../python/sistema/020_Relatorio_consolidado_Windows.py) e gera um painel visual em um único arquivo HTML, que abre em qualquer navegador, sem internet e sem instalar pacotes.

## O que ele mostra

- Situação geral (`OK`, `ALERTA` ou `ERRO`) no cabeçalho.
- Contadores por situação.
- Um cartão para cada seção do 020: sistema e memória, espaço em disco, saúde reportada dos discos, firewall e teste de download opcional.
- Barras de uso para memória e para cada unidade, que mudam de cor abaixo do limite configurado.

## Pré-requisitos

- Windows.
- Python 3.8 ou superior.
- Windows PowerShell 5.1 ou PowerShell 7 no `PATH` (usado pelo 020 na saúde dos discos e no firewall).
- O arquivo `020_Relatorio_consolidado_Windows.py` na mesma pasta do 021.
- Somente a biblioteca padrão do Python.

## Execução

Padrão (gera `dashboard_windows.html` na pasta atual):

```powershell
python .\python\sistema\021_Dashboard_HTML_Windows.py
```

Com arquivo de saída personalizado e abertura automática no navegador:

```powershell
python .\python\sistema\021_Dashboard_HTML_Windows.py --saida C:\Temp\painel.html --abrir
```

O 021 aceita também os argumentos do 020, como `--limite-disco`, `--limite-memoria`, `--url-teste`, `--teste-mb`, `--banda-minima` e `--timeout`:

```powershell
python .\python\sistema\021_Dashboard_HTML_Windows.py `
    --limite-disco 20 `
    --url-teste https://servidor01/arquivo `
    --banda-minima 50
```

Os endereços e caminhos são exemplos. Use somente destinos autorizados.

## Argumentos do 021

| Argumento | Descrição |
|---|---|
| `--saida` | Caminho do arquivo HTML gerado (padrão: `dashboard_windows.html`). |
| `--abrir` | Abre o painel no navegador padrão ao final. |

## Códigos de saída

| Código | Significado |
|---|---|
| 0 | Painel gerado, todas as seções `OK` (ou `NAO EXECUTADO`). |
| 1 | Argumento inválido, 020 ausente, sistema não suportado ou erro inesperado. |
| 2 | Painel gerado, com ao menos uma seção em `ALERTA` ou `ERRO`. |

## Cuidados de interpretação

- O painel é um retrato do momento da execução e não se atualiza sozinho. Para acompanhar ao longo do dia, agende a execução.
- Nas barras, a parte preenchida representa o espaço usado e a parte escura representa o espaço livre. O percentual livre aparece no rótulo.
- `OK` não é garantia completa do ambiente. `Healthy` não substitui backup nem diagnóstico de disco.
- As barras de memória e de disco são montadas a partir do texto do 020. Se o formato do relatório mudar, ajuste a leitura no 021.
- O painel exibe o nome do computador. Revise antes de compartilhar o arquivo.
- O 021 grava um arquivo HTML. O 020 não grava arquivos.
- O firewall é apenas consultado; nada é alterado.

## Validação

Executado em 16/12/2026 em dois ambientes Windows 11, com leitura real do sistema:

- Máquina virtual de laboratório (Windows 11 Pro): memória, espaço em disco, saúde dos discos e firewall em `OK`.
- Máquina física: seis unidades fixas e quatro dispositivos de armazenamento (incluindo USB), com todas as seções em `OK`.

Em ambos, o teste de download ficou como `NAO EXECUTADO` (sem `--url-teste`).

Os cenários de `ALERTA` e `ERRO` foram verificados apenas com dados simulados, e o teste de download com `--url-teste` ainda não foi validado. Revise e teste em um ambiente adequado antes de uso em produção.
