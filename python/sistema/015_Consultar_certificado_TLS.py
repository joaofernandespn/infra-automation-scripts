# Finalidade:
#     Consultar o certificado TLS apresentado por servidores (servidor ou
#     servidor:porta), mostrando a data de vencimento e os dias restantes, e
#     classificar cada destino como OK, A VENCER, VENCIDO, INVALIDO ou ERRO.
#
# Pre-requisitos:
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao).
#     Autorizacao para consultar os destinos informados.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 015.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 015_Consultar_certificado_TLS.py servidor01
#     python 015_Consultar_certificado_TLS.py servidor01:8443 servidor02
#     python 015_Consultar_certificado_TLS.py servidor01 --dias 45
#     python 015_Consultar_certificado_TLS.py servidor01 --timeout 10
#
# Codigos de saida:
#     0 = todos os destinos OK.
#     1 = argumento invalido ou erro inesperado (nenhuma consulta feita).
#     2 = consultas concluidas, mas ao menos um destino sem situacao OK.
#
# Limitacoes:
#     Usa a verificacao padrao do Python (cadeia de confianca e nome do
#     servidor). Nao a desativa nem oferece opcao para ignorar erros.
#     Quando a verificacao falha por vencimento, a data nao pode ser lida;
#     o destino e marcado como VENCIDO sem informar a data.
#     Nao verifica revogacao do certificado nem a configuracao completa do TLS.
#     Redes com inspecao de TLS (proxy corporativo) podem gerar INVALIDO.
#     Consulta somente o certificado que o servidor apresenta para o nome
#     informado; nao lista certificados instalados no computador.
#     Os destinos sao consultados em sequencia.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import socket
import ssl
import sys
import time
from datetime import datetime

# Padroes ajustaveis por argumento (--dias e --timeout).
PORTA_PADRAO = 443
DIAS_PADRAO = 30
TIMEOUT_PADRAO = 5.0
TIMEOUT_MINIMO = 0.5
TIMEOUT_MAXIMO = 60.0
DIAS_MAXIMO = 3650

# Codigo do OpenSSL para "certificado vencido" (X509_V_ERR_CERT_HAS_EXPIRED).
CODIGO_VENCIDO = 10
SEGUNDOS_POR_DIA = 86400


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a destino sem OK)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def validar_porta(texto, original):
    if not texto.isdigit() or not 1 <= int(texto) <= 65535:
        raise ValueError(f"porta invalida em '{original}' (use 1 a 65535)")
    return int(texto)


def separar_destino(texto):
    """Converte 'servidor[:porta]' em (servidor, porta) ou levanta ValueError."""
    texto = texto.strip()

    # Endereco IPv6 vem entre colchetes: [::1] ou [::1]:443
    if texto.startswith("["):
        fim = texto.find("]")
        resto = texto[fim + 1:] if fim != -1 else None
        if resto is None or (resto != "" and not resto.startswith(":")):
            raise ValueError(f"formato invalido: '{texto}'")
        servidor = texto[1:fim]
        porta = validar_porta(resto[1:], texto) if resto else PORTA_PADRAO
    elif texto.count(":") == 0:
        servidor, porta = texto, PORTA_PADRAO
    elif texto.count(":") == 1:
        servidor, _, porta_txt = texto.partition(":")
        porta = validar_porta(porta_txt, texto)
    else:
        raise ValueError(f"IPv6 deve vir entre colchetes: '{texto}'")

    if not servidor:
        raise ValueError(f"servidor vazio em '{texto}'")
    return servidor, porta


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Consulta o certificado TLS apresentado por servidores."
    )
    parser.add_argument(
        "destinos",
        nargs="+",
        help="Destinos no formato servidor ou servidor:porta (padrao 443).",
    )
    parser.add_argument(
        "--dias",
        type=int,
        default=DIAS_PADRAO,
        help=f"Marca A VENCER se faltar menos que isto, em dias "
             f"(padrao: {DIAS_PADRAO}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=TIMEOUT_PADRAO,
        help=f"Tempo de espera da conexao, em segundos "
             f"(padrao: {TIMEOUT_PADRAO:g}).",
    )
    args = parser.parse_args()

    if not 1 <= args.dias <= DIAS_MAXIMO:
        parser.error(f"--dias deve estar entre 1 e {DIAS_MAXIMO}.")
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


# 3. Consulta de um destino.
def campo_do_certificado(grupos, chave):
    """Busca um campo (ex.: commonName) em subject ou issuer do certificado."""
    for grupo in grupos or ():
        for nome, valor in grupo:
            if nome == chave:
                return valor
    return "nao informado"


def consultar_destino(servidor, porta, timeout, dias, contexto):
    """Retorna um dicionario com situacao, vencimento e detalhe."""
    resultado = {"situacao": "ERRO", "vencimento": "-", "dias": "-", "detalhe": ""}

    try:
        # Conecta por TCP e inicia o TLS; server_hostname ativa SNI e a
        # verificacao do nome do servidor.
        with socket.create_connection((servidor, porta), timeout=timeout) as bruto:
            with contexto.wrap_socket(bruto, server_hostname=servidor) as tls:
                cert = tls.getpeercert()
    except ssl.SSLCertVerificationError as erro:
        if erro.verify_code == CODIGO_VENCIDO:
            resultado["situacao"] = "VENCIDO"
            resultado["detalhe"] = "certificado vencido (data nao disponivel)"
        else:
            resultado["situacao"] = "INVALIDO"
            resultado["detalhe"] = erro.verify_message
        return resultado
    except ssl.SSLError as erro:
        resultado["detalhe"] = f"falha no TLS: {erro.reason or erro}"
        return resultado
    except (socket.timeout, TimeoutError):
        resultado["detalhe"] = f"sem resposta em {timeout:g}s"
        return resultado
    except ConnectionRefusedError:
        resultado["detalhe"] = "conexao recusada pelo destino"
        return resultado
    except socket.gaierror as erro:
        resultado["detalhe"] = f"nome nao resolvido: {erro}"
        return resultado
    except OSError as erro:
        resultado["detalhe"] = f"{type(erro).__name__}: {erro}"
        return resultado

    # Converte o texto notAfter do certificado em data e calcula os dias.
    fim = ssl.cert_time_to_seconds(cert["notAfter"])
    restantes = (fim - time.time()) / SEGUNDOS_POR_DIA
    resultado["vencimento"] = (
        datetime.fromtimestamp(fim).astimezone().strftime("%Y-%m-%d %H:%M")
    )
    resultado["dias"] = int(restantes // 1)

    if restantes < 0:
        resultado["situacao"] = "VENCIDO"
    elif restantes < dias:
        resultado["situacao"] = "A VENCER"
    else:
        resultado["situacao"] = "OK"

    cn = campo_do_certificado(cert.get("subject"), "commonName")
    emissor = campo_do_certificado(cert.get("issuer"), "organizationName")
    resultado["detalhe"] = f"CN={cn}; emissor={emissor}"
    return resultado


# 4. Apresentacao do relatorio no terminal.
def apresentar(linhas, dias):
    print("=" * 84)
    print("SCRIPT 015 - CONSULTAR CERTIFICADO TLS")
    print("=" * 84)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    print(f"Marca A VENCER quando faltarem menos de {dias} dia(s).")
    print("-" * 84)

    largura = max(26, max(len(item["destino"]) for item in linhas) + 2)
    print(f"{'Destino':<{largura}}{'Situacao':<10}{'Vencimento':<18}"
          f"{'Dias':>6}  Detalhe")

    for item in linhas:
        print(f"{item['destino']:<{largura}}{item['situacao']:<10}"
              f"{item['vencimento']:<18}{item['dias']:>6}  {item['detalhe']}")

    print("-" * 84)
    print("Consulta concluida.")
    print("Horarios no fuso local. Somente o certificado apresentado foi lido.")
    print("Nenhum dado foi enviado aos destinos alem da negociacao TLS.")


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        args = ler_argumentos()
        contexto = ssl.create_default_context()

        linhas = []
        for servidor, porta in args.alvos:
            item = consultar_destino(servidor, porta, args.timeout, args.dias, contexto)
            nome = f"[{servidor}]" if ":" in servidor else servidor
            item["destino"] = f"{nome}:{porta}"
            linhas.append(item)

        apresentar(linhas, args.dias)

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
