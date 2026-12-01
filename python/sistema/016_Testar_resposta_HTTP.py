# Finalidade:
#     Testar se enderecos web (http ou https) respondem com o codigo HTTP
#     esperado e medir o tempo de resposta. Classifica cada endereco como
#     OK, DIVERGENTE ou ERRO.
#
# Pre-requisitos:
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao).
#     Autorizacao para consultar os enderecos informados.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 016.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 016_Testar_resposta_HTTP.py https://servidor01/
#     python 016_Testar_resposta_HTTP.py https://servidor01/ http://servidor02:8080/saude
#     python 016_Testar_resposta_HTTP.py https://servidor01/ --esperado 200,301
#     python 016_Testar_resposta_HTTP.py https://servidor01/ --metodo HEAD --timeout 5
#
# Codigos de saida:
#     0 = todos os enderecos OK.
#     1 = argumento invalido ou erro inesperado (nenhuma consulta feita).
#     2 = consultas concluidas, mas ao menos um endereco sem situacao OK.
#
# Limitacoes:
#     Envia uma requisicao GET (ou HEAD) por endereco; nao le o conteudo.
#     Nao segue redirecionamentos: informa o codigo 3xx e o destino indicado.
#     Mantem a verificacao do certificado ligada; nao ha opcao para ignorar.
#     Codigo esperado nao prova que a pagina ou a aplicacao estao corretas.
#     Nao envia credenciais; enderecos com usuario e senha sao recusados.
#     Os enderecos sao consultados em sequencia.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

# Padroes ajustaveis por argumento (--timeout, --esperado e --metodo).
TIMEOUT_PADRAO = 10.0
TIMEOUT_MINIMO = 0.5
TIMEOUT_MAXIMO = 120.0
ESPERADO_PADRAO = "200"
METODOS_ACEITOS = ("GET", "HEAD")
IDENTIFICACAO = "infra-automation-scripts/016"


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a endereco sem OK)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def validar_url(texto):
    """Aceita somente http e https, sem usuario e senha na URL."""
    url = texto.strip()
    partes = urllib.parse.urlparse(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError(f"use um endereco http:// ou https:// ('{texto}')")
    if partes.username or partes.password:
        raise ValueError("nao informe usuario ou senha na URL")
    return url


def ler_codigos(texto):
    """Converte '200,301' em um conjunto de codigos HTTP validos."""
    codigos = set()
    for parte in texto.split(","):
        parte = parte.strip()
        if not parte.isdigit() or not 100 <= int(parte) <= 599:
            raise ValueError(f"codigo HTTP invalido: '{parte}' (use 100 a 599)")
        codigos.add(int(parte))
    return codigos


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Testa o codigo HTTP e o tempo de resposta de enderecos web."
    )
    parser.add_argument("urls", nargs="+", help="Enderecos http:// ou https://.")
    parser.add_argument(
        "--esperado",
        default=ESPERADO_PADRAO,
        help=f"Codigos HTTP aceitos, separados por virgula "
             f"(padrao: {ESPERADO_PADRAO}).",
    )
    parser.add_argument(
        "--metodo",
        default="GET",
        type=str.upper,
        help="GET (padrao) ou HEAD.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=TIMEOUT_PADRAO,
        help=f"Tempo de espera, em segundos (padrao: {TIMEOUT_PADRAO:g}).",
    )
    args = parser.parse_args()

    if args.metodo not in METODOS_ACEITOS:
        parser.error("--metodo deve ser GET ou HEAD.")
    if not TIMEOUT_MINIMO <= args.timeout <= TIMEOUT_MAXIMO:
        parser.error(
            f"--timeout deve estar entre {TIMEOUT_MINIMO:g} e "
            f"{TIMEOUT_MAXIMO:g}."
        )

    try:
        args.codigos = ler_codigos(args.esperado)
        args.enderecos = [validar_url(u) for u in args.urls]
    except ValueError as erro:
        parser.error(str(erro))
    return args


# 3. Consulta de um endereco.
class SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    """Impede o redirecionamento automatico para informar o codigo 3xx."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def consultar_url(url, metodo, timeout, codigos):
    """Retorna um dicionario com situacao, codigo HTTP, tempo e detalhe."""
    pedido = urllib.request.Request(
        url, method=metodo, headers={"User-Agent": IDENTIFICACAO}
    )
    abridor = urllib.request.build_opener(SemRedirecionamento)
    resultado = {"url": url, "situacao": "ERRO", "codigo": "-", "detalhe": ""}
    codigo, destino = None, None

    inicio = time.perf_counter()
    try:
        with abridor.open(pedido, timeout=timeout) as resposta:
            codigo = resposta.status
            destino = resposta.headers.get("Location")
    except urllib.error.HTTPError as erro:
        # Codigos 3xx (sem seguir), 4xx e 5xx chegam aqui, mas houve resposta.
        codigo = erro.code
        destino = erro.headers.get("Location") if erro.headers else None
        erro.close()
    except urllib.error.URLError as erro:
        motivo = erro.reason
        resultado["detalhe"] = f"{type(motivo).__name__}: {motivo}"
    except (socket.timeout, TimeoutError):
        resultado["detalhe"] = f"sem resposta em {timeout:g}s"
    except (OSError, ValueError) as erro:
        resultado["detalhe"] = f"{type(erro).__name__}: {erro}"
    resultado["tempo"] = (time.perf_counter() - inicio) * 1000

    if codigo is not None:
        resultado["codigo"] = codigo
        resultado["situacao"] = "OK" if codigo in codigos else "DIVERGENTE"
        if destino:
            resultado["detalhe"] = f"destino indicado: {destino}"
    return resultado


# 4. Apresentacao do relatorio no terminal.
def apresentar(linhas, args):
    print("=" * 78)
    print("SCRIPT 016 - TESTAR RESPOSTA HTTP")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    esperados = ", ".join(str(c) for c in sorted(args.codigos))
    print(f"Metodo: {args.metodo} | Codigos esperados: {esperados} | "
          f"Tempo de espera: {args.timeout:g}s")
    print("-" * 78)
    print(f"{'Situacao':<12}{'HTTP':>5}{'Tempo ms':>10}  Endereco")

    for item in linhas:
        print(f"{item['situacao']:<12}{str(item['codigo']):>5}"
              f"{item['tempo']:>10.0f}  {item['url']}")
        if item["detalhe"]:
            print(f"{'':<28}{item['detalhe']}")

    print("-" * 78)
    print("Consulta concluida.")
    print("O codigo esperado nao comprova que a aplicacao esta correta.")
    print("Nenhum redirecionamento foi seguido e nenhum conteudo foi lido.")


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        args = ler_argumentos()
        linhas = [
            consultar_url(url, args.metodo, args.timeout, args.codigos)
            for url in args.enderecos
        ]
        apresentar(linhas, args)

        if any(item["situacao"] != "OK" for item in linhas):
            return 2
        return 0
    except Exception as erro:
        print(
            f"ERRO: consulta nao concluida. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
