# Finalidade:
#     Consultar os eventos criticos e de erro recentes dos logs System e
#     Application do Windows, resumindo por nivel e por origem e listando os
#     mais recentes.
#
# Pre-requisitos:
#     Windows com o comando wevtutil disponivel.
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao; o wevtutil e um
#     comando do proprio Windows).
#     Permissao de leitura nos logs consultados.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 019.
#     Versao em Python do conceito do Script 005 (PowerShell).
#
# Versao:
#     1.0.0
#
# Uso:
#     python 019_Consultar_eventos_criticos_e_erros.py
#     python 019_Consultar_eventos_criticos_e_erros.py --horas 48
#     python 019_Consultar_eventos_criticos_e_erros.py --logs System --limite 20
#
# Codigos de saida:
#     0 = consulta concluida, sem eventos criticos ou de erro no periodo.
#     1 = argumento invalido, falha na consulta ou erro inesperado.
#     2 = consulta concluida, com ao menos um evento encontrado.
#
# Limitacoes:
#     Consulta somente os niveis Critico (1) e Erro (2).
#     O limite vale para cada log; o resultado combinado tambem e cortado
#     no limite, e o script avisa quando pode haver outros eventos.
#     Nenhum evento encontrado nao significa ausencia de problemas.
#     Nao consulta o log Security, nao limpa nem exporta registros.
#     A mensagem aparece resumida em uma linha e pode conter dados sensiveis.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone

# Padroes ajustaveis por argumento (--horas, --limite e --logs).
HORAS_PADRAO = 24
HORAS_MAXIMO = 720
LIMITE_PADRAO = 50
LIMITE_MAXIMO = 500
LOGS_ACEITOS = ("System", "Application")
NIVEIS = {"1": "Critico", "2": "Erro"}
NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"
TIMEOUT_COMANDO = 60
TAMANHO_MENSAGEM = 90


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a eventos encontrados)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Consulta eventos criticos e de erro recentes no Windows."
    )
    parser.add_argument(
        "--horas", type=int, default=HORAS_PADRAO,
        help=f"Periodo consultado, em horas (padrao: {HORAS_PADRAO}).",
    )
    parser.add_argument(
        "--limite", type=int, default=LIMITE_PADRAO,
        help=f"Maximo de eventos por log (padrao: {LIMITE_PADRAO}).",
    )
    parser.add_argument(
        "--logs", nargs="+", choices=LOGS_ACEITOS, default=list(LOGS_ACEITOS),
        help="Logs consultados (padrao: System e Application).",
    )
    args = parser.parse_args()

    if not 1 <= args.horas <= HORAS_MAXIMO:
        parser.error(f"--horas deve estar entre 1 e {HORAS_MAXIMO}.")
    if not 1 <= args.limite <= LIMITE_MAXIMO:
        parser.error(f"--limite deve estar entre 1 e {LIMITE_MAXIMO}.")
    return args


# 3. Coleta e interpretacao dos eventos.
def decodificar(dados):
    """Converte a saida do wevtutil em texto (UTF-8, pagina ANSI ou OEM)."""
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    # O wevtutil usa a pagina ANSI do Windows ao redirecionar a saida.
    for codificacao in ("mbcs", "cp1252", "oem", "cp850"):
        try:
            return dados.decode(codificacao)
        except (LookupError, UnicodeDecodeError):
            continue
    return dados.decode("latin-1", errors="replace")

def converter_tempo(valor):
    """Converte o SystemTime do evento (UTC) para o horario local."""
    texto = valor.rstrip("Z")
    if "." in texto:
        base, fracao = texto.split(".", 1)
        texto = f"{base}.{fracao[:6]}"
    return datetime.fromisoformat(texto).replace(tzinfo=timezone.utc).astimezone()


def interpretar_eventos(xml_texto, log):
    """Le o XML renderizado do wevtutil e devolve uma lista de eventos."""
    xml_texto = xml_texto.strip()
    if not xml_texto:
        return []
    raiz = ET.fromstring("<Eventos>" + xml_texto + "</Eventos>")
    eventos = []
    for evento in raiz:
        sistema = evento.find(f"{NS}System")
        if sistema is None:
            continue
        provedor = sistema.find(f"{NS}Provider")
        id_evento = sistema.find(f"{NS}EventID")
        nivel = sistema.find(f"{NS}Level")
        tempo = sistema.find(f"{NS}TimeCreated")
        mensagem = evento.find(f"{NS}RenderingInfo/{NS}Message")
        texto = " ".join((mensagem.text or "").split()) if mensagem is not None else ""
        eventos.append({
            "log": log,
            "origem": provedor.get("Name") if provedor is not None else "-",
            "id": (id_evento.text or "-").strip() if id_evento is not None else "-",
            "nivel": NIVEIS.get((nivel.text or "").strip(), "Outro") if nivel is not None else "Outro",
            "quando": converter_tempo(tempo.get("SystemTime")),
            "mensagem": texto or "(sem mensagem renderizada)",
        })
    return eventos


def consultar_log(log, horas, limite):
    """Consulta um log e devolve (eventos, quantidade_atingiu_limite)."""
    milissegundos = horas * 3600 * 1000
    filtro = (
        f"*[System[(Level=1 or Level=2) and "
        f"TimeCreated[timediff(@SystemTime) <= {milissegundos}]]]"
    )
    comando = [
        "wevtutil", "qe", log, f"/q:{filtro}", f"/c:{limite}",
        "/rd:true", "/f:RenderedXml",
    ]
    resultado = subprocess.run(comando, capture_output=True, timeout=TIMEOUT_COMANDO)
    if resultado.returncode != 0:
        detalhe = decodificar(resultado.stderr).strip() or "sem detalhe"
        raise RuntimeError(f"falha ao consultar o log {log}: {detalhe}")
    eventos = interpretar_eventos(decodificar(resultado.stdout), log)
    return eventos, len(eventos) >= limite


# 4. Apresentacao do relatorio no terminal.
def apresentar(eventos, limite_atingido, args):
    eventos = sorted(eventos, key=lambda e: e["quando"], reverse=True)
    exibidos = eventos[:args.limite]
    por_nivel = Counter(e["nivel"] for e in eventos)
    por_origem = Counter(e["origem"] for e in eventos)

    print("=" * 78)
    print("SCRIPT 019 - EVENTOS CRITICOS E ERROS RECENTES")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    print(f"Periodo: ultimas {args.horas} h | Logs: {', '.join(args.logs)} "
          f"| Limite por log: {args.limite}")
    print("-" * 78)

    if not eventos:
        print("Nenhum evento critico ou de erro encontrado no periodo.")
        print("Isso nao significa ausencia de problemas.")
        return 0

    print(f"Eventos encontrados: {len(eventos)} "
          f"(Critico: {por_nivel.get('Critico', 0)}, Erro: {por_nivel.get('Erro', 0)})")
    if limite_atingido or len(eventos) > args.limite:
        print("AVISO: o limite foi atingido; pode haver outros eventos no periodo.")
    print("Origens mais frequentes:")
    for origem, qtd in por_origem.most_common(5):
        print(f"  {qtd:>4}  {origem}")
    print("-" * 78)
    print("Mais recentes:")
    for e in exibidos:
        mensagem = e["mensagem"]
        if len(mensagem) > TAMANHO_MENSAGEM:
            mensagem = mensagem[:TAMANHO_MENSAGEM - 3] + "..."
        print(f"{e['quando'].strftime('%d/%m/%Y %H:%M:%S')} | {e['log']:<11} | "
              f"{e['nivel']:<7} | ID {e['id']:<6} | {e['origem']}")
        print(f"    {mensagem}")
    print("-" * 78)
    print("Consulta concluida. Use a saida como triagem, com o contexto do incidente.")
    return len(eventos)


# 5. Fluxo principal e tratamento basico de erros.
def main():
    try:
        if sys.platform != "win32":
            print("ERRO: este script foi feito para Windows.", file=sys.stderr)
            return 1
        args = ler_argumentos()
        eventos, atingiu = [], False
        for log in args.logs:
            encontrados, limite_log = consultar_log(log, args.horas, args.limite)
            eventos.extend(encontrados)
            atingiu = atingiu or limite_log
        total = apresentar(eventos, atingiu, args)
        return 2 if total else 0
    except Exception as erro:
        print(
            f"ERRO: consulta nao concluida. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
