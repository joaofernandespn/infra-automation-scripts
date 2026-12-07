# Finalidade:
#     Listar os processos que mais consomem memoria no Windows e sinalizar
#     os que ultrapassam um limite informado. Opcionalmente soma os processos
#     de mesmo nome (por exemplo, varias instancias de um navegador).
#
# Pre-requisitos:
#     Windows com o comando tasklist disponivel.
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao; o tasklist e um
#     comando do proprio Windows).
#     Permissao para listar processos. Alguns processos protegidos podem
#     aparecer com informacao limitada.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 017.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 017_Consultar_processos_por_memoria.py
#     python 017_Consultar_processos_por_memoria.py --top 15
#     python 017_Consultar_processos_por_memoria.py --limite-mb 2048
#     python 017_Consultar_processos_por_memoria.py --agrupar
#
# Codigos de saida:
#     0 = nenhum processo acima do limite.
#     1 = argumento invalido, sistema nao suportado ou erro inesperado.
#     2 = consulta concluida, com ao menos um processo acima do limite.
#
# Limitacoes:
#     Usa o valor "Mem Usage" do tasklist (conjunto de trabalho), que pode
#     diferir do valor exibido no Gerenciador de Tarefas.
#     Mostra um retrato do momento da consulta; o consumo muda a todo instante.
#     Memoria alta, isoladamente, nao prova defeito: avalie o contexto.
#     Nao encerra processos nem altera configuracoes.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import csv
import io
import subprocess
import sys
from datetime import datetime

# Padroes ajustaveis por argumento (--top e --limite-mb).
TOP_PADRAO = 10
TOP_MAXIMO = 100
LIMITE_PADRAO_MB = 1024.0
LIMITE_MAXIMO_MB = 1048576.0
TIMEOUT_COMANDO = 30


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a processo acima do limite)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Lista os processos que mais consomem memoria no Windows."
    )
    parser.add_argument(
        "--top", type=int, default=TOP_PADRAO,
        help=f"Quantidade de itens exibidos (padrao: {TOP_PADRAO}).",
    )
    parser.add_argument(
        "--limite-mb", type=float, default=LIMITE_PADRAO_MB,
        help=f"Limite de memoria, em MB, para o alerta (padrao: {LIMITE_PADRAO_MB:g}).",
    )
    parser.add_argument(
        "--agrupar", action="store_true",
        help="Soma os processos que tem o mesmo nome.",
    )
    args = parser.parse_args()

    if not 1 <= args.top <= TOP_MAXIMO:
        parser.error(f"--top deve estar entre 1 e {TOP_MAXIMO}.")
    if not 0 < args.limite_mb <= LIMITE_MAXIMO_MB:
        parser.error(f"--limite-mb deve ser maior que 0 e no maximo {LIMITE_MAXIMO_MB:g}.")
    return args


# 3. Coleta e interpretacao da saida do tasklist.
def decodificar(dados):
    """Converte a saida do comando em texto, tentando UTF-8 e a pagina OEM."""
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        pass
    for codificacao in ("oem", "cp850"):
        try:
            return dados.decode(codificacao)
        except (LookupError, UnicodeDecodeError):
            continue
    return dados.decode("latin-1", errors="replace")


def interpretar_tasklist(texto):
    """Le o CSV do tasklist e devolve nome, PID e memoria em MB."""
    processos = []
    for linha in csv.reader(io.StringIO(texto)):
        if len(linha) < 5:
            continue
        pid = linha[1].strip()
        # Mantem so os digitos: o separador de milhar muda conforme o idioma.
        digitos = "".join(c for c in linha[4] if c.isdigit())
        if not pid.isdigit() or not digitos:
            continue
        processos.append(
            {"nome": linha[0], "pid": int(pid), "mem_mb": int(digitos) / 1024,
             "instancias": 1}
        )
    return processos


def coletar_processos():
    resultado = subprocess.run(
        ["tasklist", "/fo", "csv", "/nh"],
        capture_output=True, timeout=TIMEOUT_COMANDO,
    )
    if resultado.returncode != 0:
        raise RuntimeError("o tasklist retornou erro ao listar os processos.")
    processos = interpretar_tasklist(decodificar(resultado.stdout))
    if not processos:
        raise RuntimeError("nenhum processo foi interpretado na saida do tasklist.")
    return processos


def agrupar_por_nome(processos):
    grupos = {}
    for item in processos:
        grupo = grupos.setdefault(
            item["nome"].lower(),
            {"nome": item["nome"], "pid": "-", "mem_mb": 0.0, "instancias": 0},
        )
        grupo["mem_mb"] += item["mem_mb"]
        grupo["instancias"] += 1
    return list(grupos.values())


# 4. Apresentacao do relatorio no terminal.
def apresentar(processos, args):
    ordenados = sorted(processos, key=lambda p: p["mem_mb"], reverse=True)
    acima = [p for p in ordenados if p["mem_mb"] > args.limite_mb]

    print("=" * 78)
    print("SCRIPT 017 - PROCESSOS POR CONSUMO DE MEMORIA")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    modo = "agrupado por nome" if args.agrupar else "por processo"
    print(f"Itens: {len(ordenados)} ({modo}) | Exibindo: {min(args.top, len(ordenados))} "
          f"| Limite: {args.limite_mb:g} MB")
    print("-" * 78)
    print(f"{'Situacao':<10}{'Memoria MB':>12}{'PID/Inst.':>11}  Processo")

    for item in ordenados[:args.top]:
        situacao = "ALERTA" if item["mem_mb"] > args.limite_mb else "OK"
        ident = f"{item['instancias']}x" if args.agrupar else str(item["pid"])
        print(f"{situacao:<10}{item['mem_mb']:>12.1f}{ident:>11}  {item['nome']}")

    print("-" * 78)
    print(f"Itens acima do limite: {len(acima)}")
    print("Consulta concluida.")
    print("Memoria alta nao prova defeito. Nenhum processo foi alterado.")
    return len(acima)


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        if sys.platform != "win32":
            print("ERRO: este script foi feito para Windows.", file=sys.stderr)
            return 1
        args = ler_argumentos()
        processos = coletar_processos()
        if args.agrupar:
            processos = agrupar_por_nome(processos)
        acima = apresentar(processos, args)
        return 2 if acima else 0
    except Exception as erro:
        print(
            f"ERRO: consulta nao concluida. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
