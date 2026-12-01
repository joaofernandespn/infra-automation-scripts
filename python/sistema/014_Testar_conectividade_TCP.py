# Finalidade:
#     Testar a conectividade TCP com destinos informados no formato
#     servidor:porta e classificar cada resultado como SUCESSO, RECUSADA,
#     TIMEOUT ou ERRO.
#
# Pre-requisitos:
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao).
#     Autorizacao para testar os destinos informados.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 014.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 014_Testar_conectividade_TCP.py servidor01:443
#     python 014_Testar_conectividade_TCP.py servidor01:443 10.0.0.10:3389
#     python 014_Testar_conectividade_TCP.py servidor01:443 --timeout 5
#     python 014_Testar_conectividade_TCP.py [::1]:443
#
# Codigos de saida:
#     0 = todos os destinos com SUCESSO.
#     1 = argumento invalido ou erro inesperado (nenhum teste foi feito).
#     2 = testes concluidos, mas ao menos um destino sem SUCESSO.
#
# Limitacoes:
#     Apenas abre e fecha uma conexao TCP; nao envia dados.
#     SUCESSO nao valida autenticacao, TLS nem o funcionamento da aplicacao.
#     RECUSADA e TIMEOUT sao indicios, nao uma causa confirmada.
#     Os destinos sao testados em sequencia; o tempo total pode ser longo.
#     Se o nome resolver para varios enderecos, o limite de tempo vale para
#     cada tentativa e o resultado reflete o desfecho das tentativas.
#     Nao faz varredura de portas: testa somente o que foi informado.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import socket
import sys
import time
from datetime import datetime

# Tempo de espera padrao, em segundos, e faixa aceita. Altere com --timeout.
TIMEOUT_PADRAO = 3.0
TIMEOUT_MINIMO = 0.1
TIMEOUT_MAXIMO = 60.0


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a falha de teste)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def separar_destino(texto):
    """Converte 'servidor:porta' em (servidor, porta) ou levanta ValueError."""
    texto = texto.strip()

    # Endereco IPv6 vem entre colchetes: [::1]:443
    if texto.startswith("["):
        fim = texto.find("]")
        if fim == -1 or texto[fim + 1:fim + 2] != ":":
            raise ValueError(f"formato invalido: '{texto}'")
        servidor, porta_txt = texto[1:fim], texto[fim + 2:]
    else:
        servidor, separador, porta_txt = texto.rpartition(":")
        if not separador or ":" in servidor:
            raise ValueError(f"use servidor:porta (recebido '{texto}')")

    if not servidor:
        raise ValueError(f"servidor vazio em '{texto}'")
    if not porta_txt.isdigit() or not 1 <= int(porta_txt) <= 65535:
        raise ValueError(f"porta invalida em '{texto}' (use 1 a 65535)")

    return servidor, int(porta_txt)


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Testa conectividade TCP com destinos servidor:porta."
    )
    parser.add_argument(
        "destinos",
        nargs="+",
        help="Destinos no formato servidor:porta (ex.: servidor01:443).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=TIMEOUT_PADRAO,
        help=f"Tempo de espera por tentativa, em segundos "
             f"(padrao: {TIMEOUT_PADRAO:g}).",
    )
    args = parser.parse_args()

    if not TIMEOUT_MINIMO <= args.timeout <= TIMEOUT_MAXIMO:
        parser.error(
            f"--timeout deve estar entre {TIMEOUT_MINIMO:g} e "
            f"{TIMEOUT_MAXIMO:g}."
        )

    try:
        args.alvos = [separar_destino(d) for d in args.destinos]
    except ValueError as erro:
        parser.error(str(erro))
    return args


# 3. Teste de um destino.
def testar_destino(servidor, porta, timeout):
    """Retorna um dicionario com resultado, tempo e detalhe do teste."""
    inicio = time.perf_counter()
    resultado, detalhe = "ERRO", ""

    try:
        # create_connection resolve o nome e tenta conectar; 'with' fecha o socket.
        with socket.create_connection((servidor, porta), timeout=timeout) as conexao:
            resultado = "SUCESSO"
            detalhe = f"conectado a {conexao.getpeername()[0]}"
    except (socket.timeout, TimeoutError):
        resultado = "TIMEOUT"
        detalhe = f"sem resposta em {timeout:g}s"
    except ConnectionRefusedError:
        resultado = "RECUSADA"
        detalhe = "o destino respondeu recusando a conexao"
    except socket.gaierror as erro:
        detalhe = f"nome nao resolvido: {erro}"
    except OSError as erro:
        detalhe = f"{type(erro).__name__}: {erro}"

    milissegundos = (time.perf_counter() - inicio) * 1000
    # IPv6 volta a aparecer entre colchetes, como foi informado.
    nome = f"[{servidor}]" if ":" in servidor else servidor
    return {
        "destino": f"{nome}:{porta}",
        "resultado": resultado,
        "tempo": milissegundos,
        "detalhe": detalhe,
    }


# 4. Apresentacao do relatorio no terminal.
def apresentar(resultados, timeout):
    print("=" * 78)
    print("SCRIPT 014 - TESTAR CONECTIVIDADE TCP")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    print(f"Tempo de espera por tentativa: {timeout:g}s")
    print("-" * 78)
    # A coluna Destino acompanha o maior destino informado.
    largura = max(28, max(len(item["destino"]) for item in resultados) + 2)
    print(f"{'Destino':<{largura}}{'Resultado':<11}{'Tempo ms':>9}  Detalhe")

    for item in resultados:
        print(f"{item['destino']:<{largura}}{item['resultado']:<11}"
              f"{item['tempo']:>9.0f}  {item['detalhe']}")

    print("-" * 78)
    print("Testes concluidos.")
    print("SUCESSO confirma apenas a conexao TCP, nao a aplicacao.")
    print("Nenhum dado foi enviado aos destinos.")


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        args = ler_argumentos()
        resultados = [
            testar_destino(servidor, porta, args.timeout)
            for servidor, porta in args.alvos
        ]
        apresentar(resultados, args.timeout)

        if any(item["resultado"] != "SUCESSO" for item in resultados):
            return 2
        return 0
    except Exception as erro:
        print(
            f"ERRO: teste nao concluido. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
