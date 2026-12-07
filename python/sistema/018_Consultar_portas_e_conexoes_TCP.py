# Finalidade:
#     Listar as portas TCP em escuta e resumir as conexoes TCP por estado no
#     Windows, relacionando cada porta ao processo responsavel. Sinaliza
#     processos com muitas conexoes abertas.
#
# Pre-requisitos:
#     Windows com os comandos netstat e tasklist disponiveis.
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao; netstat e tasklist
#     sao comandos do proprio Windows).
#     Executar em terminal comum. Alguns nomes de processo podem aparecer
#     como "?" sem privilegios elevados.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 018.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 018_Consultar_portas_e_conexoes_TCP.py
#     python 018_Consultar_portas_e_conexoes_TCP.py --porta 443 3389
#     python 018_Consultar_portas_e_conexoes_TCP.py --top 5 --limite-conexoes 300
#
# Codigos de saida:
#     0 = nenhum processo acima do limite de conexoes.
#     1 = argumento invalido, sistema nao suportado ou erro inesperado.
#     2 = consulta concluida, com ao menos um processo acima do limite.
#
# Limitacoes:
#     Mostra um retrato do momento da consulta.
#     Considera somente TCP (IPv4 e IPv6); nao inclui UDP.
#     Os nomes dos estados seguem o idioma do Windows e sao exibidos como
#     o netstat os apresenta.
#     O filtro --porta considera a porta local de cada conexao.
#     Conexoes sem processo (PID 0, como TIME_WAIT) aparecem como INFO e
#     nao entram no alerta.
#     Porta em escuta nao prova que o servico esta saudavel nem acessivel
#     a partir de outro computador (o firewall nao e avaliado).
#     Nao encerra conexoes nem processos e nao altera o firewall.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import csv
import io
import subprocess
import sys
from collections import Counter
from datetime import datetime

# Padroes ajustaveis por argumento (--top e --limite-conexoes).
TOP_PADRAO = 10
TOP_MAXIMO = 100
LIMITE_CONEXOES_PADRAO = 500
LIMITE_CONEXOES_MAXIMO = 1000000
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
        description="Lista portas TCP em escuta e resume as conexoes por estado."
    )
    parser.add_argument(
        "--porta", type=int, nargs="+",
        help="Filtra por uma ou mais portas locais (1 a 65535).",
    )
    parser.add_argument(
        "--top", type=int, default=TOP_PADRAO,
        help=f"Processos com mais conexoes exibidos (padrao: {TOP_PADRAO}).",
    )
    parser.add_argument(
        "--limite-conexoes", type=int, default=LIMITE_CONEXOES_PADRAO,
        help=f"Conexoes por processo para o alerta (padrao: {LIMITE_CONEXOES_PADRAO}).",
    )
    args = parser.parse_args()

    if args.porta and any(not 1 <= p <= 65535 for p in args.porta):
        parser.error("--porta aceita valores de 1 a 65535.")
    if not 1 <= args.top <= TOP_MAXIMO:
        parser.error(f"--top deve estar entre 1 e {TOP_MAXIMO}.")
    if not 1 <= args.limite_conexoes <= LIMITE_CONEXOES_MAXIMO:
        parser.error(
            f"--limite-conexoes deve estar entre 1 e {LIMITE_CONEXOES_MAXIMO}."
        )
    return args


# 3. Coleta e interpretacao dos comandos do Windows.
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


def executar(comando):
    resultado = subprocess.run(comando, capture_output=True, timeout=TIMEOUT_COMANDO)
    return resultado.returncode, decodificar(resultado.stdout)


def interpretar_netstat(texto):
    """Le as linhas TCP do netstat -ano e devolve uma lista de registros."""
    registros = []
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) < 5 or partes[0].upper() != "TCP" or not partes[-1].isdigit():
            continue
        local, remoto = partes[1], partes[2]
        endereco, _, porta = local.rpartition(":")
        if not porta.isdigit():
            continue
        registros.append({
            "endereco": endereco,
            "porta": int(porta),
            "estado": " ".join(partes[3:-1]),
            "pid": int(partes[-1]),
            # Em escuta, o destino remoto e sempre a porta 0 (independe do idioma).
            "escuta": remoto.endswith(":0"),
        })
    return registros


def coletar_conexoes():
    registros, avisos = [], []
    for protocolo in ("TCP", "TCPv6"):
        codigo, saida = executar(["netstat", "-ano", "-p", protocolo])
        if codigo != 0:
            if protocolo == "TCP":
                raise RuntimeError("o netstat retornou erro ao consultar o TCP.")
            avisos.append("consulta TCPv6 indisponivel; resultado sem IPv6.")
            continue
        registros.extend(interpretar_netstat(saida))
    return registros, avisos


def mapear_processos():
    """Relaciona PID e nome do processo; se falhar, os nomes aparecem como '?'."""
    try:
        codigo, saida = executar(["tasklist", "/fo", "csv", "/nh"])
    except (OSError, subprocess.SubprocessError):
        return {}, "nomes de processo indisponiveis."
    if codigo != 0:
        return {}, "nomes de processo indisponiveis."
    mapa = {}
    for linha in csv.reader(io.StringIO(saida)):
        if len(linha) >= 2 and linha[1].strip().isdigit():
            mapa[int(linha[1])] = linha[0]
    return mapa, None


# 4. Apresentacao do relatorio no terminal.
def apresentar(registros, nomes, avisos, args):
    if args.porta:
        registros = [r for r in registros if r["porta"] in args.porta]

    escuta = sorted(
        {(r["porta"], r["endereco"], r["pid"]) for r in registros if r["escuta"]}
    )
    conexoes = [r for r in registros if not r["escuta"]]
    por_estado = Counter(r["estado"] for r in conexoes)
    por_processo = Counter(r["pid"] for r in conexoes)
    # O PID 0 agrupa conexoes sem processo (por exemplo, TIME_WAIT): so informativo.
    acima = [pid for pid, qtd in por_processo.items()
             if pid != 0 and qtd > args.limite_conexoes]

    def nome(pid):
        if pid == 0:
            return "(sem processo associado)"
        return nomes.get(pid, "?")

    print("=" * 78)
    print("SCRIPT 018 - PORTAS E CONEXOES TCP")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    filtro = ", ".join(str(p) for p in args.porta) if args.porta else "todas"
    print(f"Portas locais filtradas: {filtro} | Limite por processo: {args.limite_conexoes}")
    for aviso in avisos:
        print(f"AVISO: {aviso}")

    print("-" * 78)
    print(f"PORTAS EM ESCUTA ({len(escuta)})")
    print(f"{'Porta':>6}  {'Endereco':<28}{'PID':>7}  Processo")
    for porta, endereco, pid in escuta:
        print(f"{porta:>6}  {endereco:<28}{pid:>7}  {nome(pid)}")

    print("-" * 78)
    print(f"CONEXOES POR ESTADO (total: {len(conexoes)})")
    for estado, qtd in por_estado.most_common():
        print(f"{qtd:>6}  {estado}")

    print("-" * 78)
    print(f"PROCESSOS COM MAIS CONEXOES (top {args.top})")
    print(f"{'Situacao':<10}{'Conexoes':>9}{'PID':>8}  Processo")
    for pid, qtd in por_processo.most_common(args.top):
        if pid == 0:
            situacao = "INFO"
        else:
            situacao = "ALERTA" if qtd > args.limite_conexoes else "OK"
        print(f"{situacao:<10}{qtd:>9}{pid:>8}  {nome(pid)}")

    print("-" * 78)
    print(f"Processos acima do limite: {len(acima)}")
    print("Consulta concluida.")
    print("Porta em escuta nao prova que o servico esta saudavel nem acessivel.")
    return len(acima)


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        if sys.platform != "win32":
            print("ERRO: este script foi feito para Windows.", file=sys.stderr)
            return 1
        args = ler_argumentos()
        registros, avisos = coletar_conexoes()
        nomes, aviso_nomes = mapear_processos()
        if aviso_nomes:
            avisos.append(aviso_nomes)
        acima = apresentar(registros, nomes, avisos, args)
        return 2 if acima else 0
    except Exception as erro:
        print(
            f"ERRO: consulta nao concluida. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
