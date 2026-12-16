# Finalidade:
#     Gerar um dashboard HTML (arquivo unico, sem internet) a partir das
#     secoes do Script 020: sistema e memoria, discos, saude dos discos,
#     firewall e teste de download opcional.
#
# Pre-requisitos:
#     Windows, Python 3.8 ou superior, PowerShell no PATH.
#     O arquivo 020_Relatorio_consolidado_Windows.py na mesma pasta.
#     Nenhum pacote externo (biblioteca padrao).
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 021 (bonus).
#
# Uso:
#     python 021_Dashboard_HTML_Windows.py
#     python 021_Dashboard_HTML_Windows.py --saida C:\Temp\painel.html --abrir
#     python 021_Dashboard_HTML_Windows.py --limite-disco 20 --url-teste https://servidor01/arquivo
#     (aceita tambem os argumentos do Script 020)
#
# Codigos de saida:
#     0 = painel gerado, todas as secoes OK (ou NAO EXECUTADO).
#     1 = argumento invalido, modulo 020 ausente ou erro inesperado.
#     2 = painel gerado, com ao menos uma secao em ALERTA ou ERRO.
#
# Limitacoes:
#     Retrato do momento da execucao; o painel nao se atualiza sozinho.
#     O painel mostra o nome do computador: revise antes de compartilhar.


# 1. Importacoes e carga do Script 020.
import html
import importlib.util
import os
import re
import sys
import webbrowser
from datetime import datetime

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQUIVO_020 = os.path.join(PASTA, "020_Relatorio_consolidado_Windows.py")
COR = {"OK": "#2ea043", "ALERTA": "#d29922", "ERRO": "#f85149", "NAO EXECUTADO": "#6e7681"}


def carregar_020():
    """Importa o Script 020 como modulo, sem executa-lo."""
    if not os.path.isfile(ARQUIVO_020):
        raise FileNotFoundError(f"Nao encontrei {ARQUIVO_020}")
    spec = importlib.util.spec_from_file_location("script020", ARQUIVO_020)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def separar_argumentos():
    """Retira --saida e --abrir do argv; o restante segue para o Script 020."""
    saida, abrir, resto, i = "dashboard_windows.html", False, [], 1
    while i < len(sys.argv):
        if sys.argv[i] == "--saida" and i + 1 < len(sys.argv):
            saida = sys.argv[i + 1]
            i += 2
            continue
        if sys.argv[i] == "--abrir":
            abrir = True
        else:
            resto.append(sys.argv[i])
        i += 1
    sys.argv = [sys.argv[0]] + resto
    return saida, abrir


# 2. Coleta (reaproveita as secoes do Script 020).
def coletar(m020, args):
    resultados = []
    for titulo, funcao in m020.SECOES:
        try:
            situacao, linhas = funcao(args)
        except Exception as erro:
            situacao, linhas = "ERRO", [f"{type(erro).__name__}: {erro}"]
        resultados.append((titulo, situacao, linhas))
    return resultados


# 3. Montagem do HTML.
def percentual_livre(linhas):
    """Extrai o primeiro '(NN.N%)' ou 'NN.N% livre' de uma linha."""
    for linha in linhas:
        achado = re.search(r"\((\d+(?:\.\d+)?)%\)", linha)
        if achado:
            return float(achado.group(1))
    return None


def barra(rotulo, livre, limite):
    cor = COR["ALERTA"] if livre < limite else COR["OK"]
    return (f'<div class="barra"><div class="rot">{html.escape(rotulo)}'
            f'<b>{livre:.1f}% livre</b></div><div class="trilho">'
            f'<div class="preench" style="width:{max(0, min(100, 100 - livre)):.1f}%;'
            f'background:{cor}"></div></div></div>')


def cartao(titulo, situacao, linhas, args):
    cor = COR.get(situacao, COR["ERRO"])
    corpo = ""
    if "DISCO" in titulo and "SAUDE" not in titulo:
        for linha in linhas:
            achado = re.search(r"\((\d+(?:\.\d+)?)%\)", linha)
            if achado:
                corpo += barra(linha.split(" ")[0], float(achado.group(1)), args.limite_disco)
    elif "MEMORIA" in titulo:
        livre = percentual_livre(linhas)
        if livre is not None:
            corpo += barra("Memoria", livre, args.limite_memoria)
    texto = "".join(f"<li>{html.escape(l)}</li>" for l in linhas)
    return (f'<section class="card" style="border-top:4px solid {cor}">'
            f'<header><h2>{html.escape(titulo)}</h2>'
            f'<span class="tag" style="background:{cor}">{html.escape(situacao)}</span>'
            f'</header>{corpo}<ul>{texto}</ul></section>')


def montar_html(resultados, args):
    contagem = {}
    for _, situacao, _ in resultados:
        contagem[situacao] = contagem.get(situacao, 0) + 1
    geral = "ERRO" if contagem.get("ERRO") else "ALERTA" if contagem.get("ALERTA") else "OK"
    resumo = "".join(
        f'<div class="kpi"><span style="color:{COR.get(k, "#fff")}">{v}</span>{html.escape(k)}</div>'
        for k, v in contagem.items())
    cartoes = "".join(cartao(t, s, l, args) for t, s, l in resultados)
    agora = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S")
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dashboard Windows - Script 021</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0d1117;color:#c9d1d9}}
.topo{{padding:28px 32px;background:linear-gradient(135deg,#161b22,#0d1117);
border-bottom:1px solid #30363d;display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between}}
h1{{margin:0;font-size:24px;color:#fff}}
.sub{{color:#8b949e;font-size:13px;margin-top:4px}}
.geral{{padding:10px 22px;border-radius:999px;font-weight:700;color:#fff;background:{COR[geral]}}}
.kpis{{display:flex;gap:14px;padding:20px 32px;flex-wrap:wrap}}
.kpi{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:14px 22px;
min-width:130px;text-align:center;font-size:13px;color:#8b949e}}
.kpi span{{display:block;font-size:34px;font-weight:700}}
.grade{{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:18px;padding:0 32px 32px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:18px}}
.card header{{display:flex;justify-content:space-between;align-items:center;gap:8px}}
.card h2{{margin:0;font-size:14px;color:#fff;letter-spacing:.5px}}
.tag{{color:#fff;font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px}}
ul{{padding-left:18px;margin:14px 0 0;font-size:13px;line-height:1.7;color:#adbac7}}
.barra{{margin-top:14px}}
.rot{{display:flex;justify-content:space-between;font-size:13px;margin-bottom:5px}}
.trilho{{height:12px;background:#21262d;border-radius:6px;overflow:hidden}}
.preench{{height:100%;border-radius:6px}}
footer{{padding:16px 32px;color:#6e7681;font-size:12px}}
</style></head><body>
<div class="topo"><div><h1>Relatorio consolidado do Windows</h1>
<div class="sub">Coleta em {agora} | Limites: disco {args.limite_disco:g}% | memoria {args.limite_memoria:g}%</div></div>
<div class="geral">Situacao geral: {geral}</div></div>
<div class="kpis">{resumo}</div>
<div class="grade">{cartoes}</div>
<footer>Script 021 | Retrato do momento. OK nao e garantia completa do ambiente. Revise o nome do computador antes de compartilhar.</footer>
</body></html>"""


# 4. Fluxo principal e tratamento basico de erros.
def main():
    try:
        if sys.platform != "win32":
            print("ERRO: este script foi feito para Windows.", file=sys.stderr)
            return 1
        saida, abrir = separar_argumentos()
        m020 = carregar_020()
        args = m020.ler_argumentos()
        resultados = coletar(m020, args)
        with open(saida, "w", encoding="utf-8") as arquivo:
            arquivo.write(montar_html(resultados, args))
        caminho = os.path.abspath(saida)
        print(f"Painel gerado: {caminho}")
        if abrir:
            webbrowser.open("file:///" + caminho.replace("\\", "/"))
        return 2 if any(s in ("ALERTA", "ERRO") for _, s, _ in resultados) else 0
    except Exception as erro:
        print(f"ERRO: painel nao gerado. {type(erro).__name__}: {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
