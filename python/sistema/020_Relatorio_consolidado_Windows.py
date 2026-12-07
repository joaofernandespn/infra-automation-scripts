# Finalidade:
#     Gerar, em uma unica execucao, um relatorio consolidado do computador
#     Windows: sistema e memoria, espaco em disco, saude reportada dos discos,
#     estado do firewall e, opcionalmente, um teste simples de download.
#
# Pre-requisitos:
#     Windows com Windows PowerShell 5.1 ou PowerShell 7 no PATH
#     (usado para a saude dos discos e o firewall).
#     Python 3.8 ou superior.
#     Nenhum pacote externo necessario (biblioteca padrao). Atencao: este
#     script chama o PowerShell do Windows, por isso nao depende apenas do Python.
#     Para o teste de download: um endereco http ou https autorizado.
#
# Autor:
#     Joao Fernandes
#
# Contexto:
#     Projeto Scripts de Infra para LinkedIn | Script 020.
#     Fechamento da serie em Python, no estilo do relatorio em PowerShell.
#
# Versao:
#     1.0.0
#
# Uso:
#     python 020_Relatorio_consolidado_Windows.py
#     python 020_Relatorio_consolidado_Windows.py --limite-disco 20
#     python 020_Relatorio_consolidado_Windows.py --url-teste https://servidor01/arquivo --banda-minima 50
#
# Codigos de saida:
#     0 = todas as secoes OK (ou NAO EXECUTADO).
#     1 = argumento invalido, sistema nao suportado ou erro inesperado.
#     2 = relatorio concluido, com ao menos uma secao em ALERTA ou ERRO.
#
# Limitacoes:
#     Mostra um retrato do momento da execucao e nao grava arquivos.
#     O tempo ligado vem do Windows e nao inclui periodos de suspensao.
#     "Healthy" nao e diagnostico completo de disco e nao substitui backup.
#     O firewall e apenas lido; o script nao o altera.
#     O teste de download inclui o tempo de conexao e mede um unico arquivo;
#     nao substitui uma ferramenta de medicao de banda.
#     O relatorio mostra o nome do computador: revise antes de compartilhar.


# 1. Importacao dos modulos da biblioteca padrao.
import argparse
import ctypes
import json
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

# Padroes ajustaveis por argumento.
LIMITE_DISCO_PADRAO = 15.0
LIMITE_MEMORIA_PADRAO = 10.0
TESTE_MB_PADRAO = 10.0
TESTE_MB_MAXIMO = 200.0
TIMEOUT_PADRAO = 15.0
TIMEOUT_POWERSHELL = 30
GIB = 1024 ** 3


# 2. Leitura e validacao dos argumentos.
class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento invalido sai com codigo 1 (o 2 e reservado a secao em ALERTA ou ERRO)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"ERRO: {message}", file=sys.stderr)
        sys.exit(1)


def validar_url(texto):
    """Aceita somente http e https, sem usuario e senha na URL."""
    partes = urllib.parse.urlparse(texto.strip())
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("--url-teste deve ser um endereco http:// ou https://")
    if partes.username or partes.password:
        raise ValueError("nao informe usuario ou senha na URL")
    return texto.strip()


def ler_argumentos():
    parser = LeitorArgumentos(
        description="Relatorio consolidado de sistema, disco, firewall e rede (Windows)."
    )
    parser.add_argument("--limite-disco", type=float, default=LIMITE_DISCO_PADRAO,
                        help=f"Percentual livre minimo por unidade (padrao: {LIMITE_DISCO_PADRAO:g}).")
    parser.add_argument("--limite-memoria", type=float, default=LIMITE_MEMORIA_PADRAO,
                        help=f"Percentual livre minimo de memoria (padrao: {LIMITE_MEMORIA_PADRAO:g}).")
    parser.add_argument("--url-teste", default=None,
                        help="Endereco autorizado para o teste de download (opcional).")
    parser.add_argument("--teste-mb", type=float, default=TESTE_MB_PADRAO,
                        help=f"Maximo a baixar no teste, em MB (padrao: {TESTE_MB_PADRAO:g}).")
    parser.add_argument("--banda-minima", type=float, default=None,
                        help="Velocidade minima esperada, em Mbps (opcional).")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_PADRAO,
                        help=f"Tempo de espera do teste, em segundos (padrao: {TIMEOUT_PADRAO:g}).")
    args = parser.parse_args()

    for nome in ("limite_disco", "limite_memoria"):
        if not 0 < getattr(args, nome) < 100:
            parser.error(f"--{nome.replace('_', '-')} deve estar entre 0 e 100 (exclusivo).")
    if not 0.1 <= args.teste_mb <= TESTE_MB_MAXIMO:
        parser.error(f"--teste-mb deve estar entre 0.1 e {TESTE_MB_MAXIMO:g}.")
    if not 1 <= args.timeout <= 120:
        parser.error("--timeout deve estar entre 1 e 120.")
    if args.banda_minima is not None and args.banda_minima <= 0:
        parser.error("--banda-minima deve ser maior que 0.")
    if args.banda_minima is not None and not args.url_teste:
        parser.error("--banda-minima exige --url-teste.")
    if args.url_teste:
        try:
            args.url_teste = validar_url(args.url_teste)
        except ValueError as erro:
            parser.error(str(erro))
    return args


# 3. Funcoes de coleta (cada uma consulta uma fonte do Windows).
class MemoriaStatus(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def consultar_memoria():
    """Retorna (total, livre) de memoria fisica, em bytes."""
    status = MemoriaStatus()
    status.dwLength = ctypes.sizeof(MemoriaStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx falhou.")
    return status.ullTotalPhys, status.ullAvailPhys


def consultar_tempo_ligado():
    """Retorna os segundos desde a inicializacao, conforme o Windows."""
    funcao = ctypes.windll.kernel32.GetTickCount64
    funcao.restype = ctypes.c_ulonglong
    return funcao() / 1000


def listar_unidades_fixas():
    """Retorna as letras das unidades fixas (tipo 3), como 'C:\\'."""
    mascara = ctypes.windll.kernel32.GetLogicalDrives()
    unidades = []
    for indice in range(26):
        if mascara >> indice & 1:
            raiz = f"{chr(65 + indice)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(raiz) == 3:
                unidades.append(raiz)
    return unidades


def executar_powershell(comando):
    """Executa um comando no PowerShell e devolve o JSON interpretado."""
    executavel = shutil.which("powershell") or shutil.which("pwsh")
    if not executavel:
        raise RuntimeError("PowerShell nao encontrado no PATH.")
    resultado = subprocess.run(
        [executavel, "-NoProfile", "-NonInteractive", "-Command",
         "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + comando],
        capture_output=True, timeout=TIMEOUT_POWERSHELL,
    )
    if resultado.returncode != 0:
        raise RuntimeError("o PowerShell retornou erro na consulta.")
    texto = resultado.stdout.decode("utf-8-sig", errors="replace").strip()
    if not texto:
        return []
    dados = json.loads(texto)
    return dados if isinstance(dados, list) else [dados]


def medir_download(url, limite_mb, timeout):
    """Baixa ate limite_mb e retorna (bytes_lidos, segundos)."""
    pedido = urllib.request.Request(url, headers={"User-Agent": "infra-automation-scripts/020"})
    maximo = int(limite_mb * 1024 * 1024)
    lidos = 0
    inicio = time.perf_counter()
    with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
        while lidos < maximo:
            bloco = resposta.read(min(65536, maximo - lidos))
            if not bloco:
                break
            lidos += len(bloco)
    return lidos, time.perf_counter() - inicio


# 4. Secoes do relatorio (cada uma devolve situacao e linhas de texto).
def secao_sistema(args):
    total, livre = consultar_memoria()
    percentual = livre / total * 100
    segundos = int(consultar_tempo_ligado())
    dias, resto = divmod(segundos, 86400)
    horas, resto = divmod(resto, 3600)
    linhas = [
        f"Computador: {socket.gethostname()}",
        f"Sistema: {platform.platform()}",
        f"Memoria: {total / GIB:.1f} GiB total | {livre / GIB:.1f} GiB livre ({percentual:.1f}%)",
        f"Tempo ligado: {dias} d {horas} h {resto // 60} min",
    ]
    situacao = "ALERTA" if percentual < args.limite_memoria else "OK"
    return situacao, linhas


def secao_discos(args):
    unidades = listar_unidades_fixas()
    if not unidades:
        return "ERRO", ["Nenhuma unidade fixa encontrada."]
    situacao, linhas = "OK", []
    for raiz in unidades:
        try:
            uso = shutil.disk_usage(raiz)
        except OSError as erro:
            situacao = "ERRO" if situacao == "OK" else situacao
            linhas.append(f"{raiz} ERRO: {erro}")
            continue
        percentual = uso.free / uso.total * 100
        marca = "ALERTA" if percentual < args.limite_disco else "OK"
        if marca == "ALERTA":
            situacao = "ALERTA"
        linhas.append(f"{raiz} {uso.free / GIB:.1f} GiB livres de {uso.total / GIB:.1f} GiB "
                      f"({percentual:.1f}%) - {marca}")
    return situacao, linhas


def secao_saude_discos(args):
    dados = executar_powershell(
        "Get-PhysicalDisk | ForEach-Object { [PSCustomObject]@{ "
        "Nome=[string]$_.FriendlyName; Saude=[string]$_.HealthStatus; "
        "Operacao=[string]$_.OperationalStatus } } | ConvertTo-Json -Compress"
    )
    if not dados:
        return "ERRO", ["Nenhum dispositivo retornado pelo Get-PhysicalDisk."]
    situacao, linhas = "OK", []
    for disco in dados:
        if disco.get("Saude") != "Healthy":
            situacao = "ALERTA"
        linhas.append(f"{disco.get('Nome')}: saude {disco.get('Saude')} | "
                      f"operacao {disco.get('Operacao')}")
    return situacao, linhas


def secao_firewall(args):
    dados = executar_powershell(
        "Get-NetFirewallProfile | ForEach-Object { [PSCustomObject]@{ "
        "Perfil=[string]$_.Name; Ativo=[string]$_.Enabled } } | ConvertTo-Json -Compress"
    )
    if not dados:
        return "ERRO", ["Nenhum perfil de firewall retornado."]
    situacao, linhas = "OK", []
    for perfil in dados:
        ativo = str(perfil.get("Ativo"))
        if ativo == "True":
            texto = "ATIVO"
        elif ativo == "False":
            texto, situacao = "DESATIVADO", "ALERTA"
        else:
            texto = "NAO CONFIGURADO"
        linhas.append(f"Perfil {perfil.get('Perfil')}: {texto}")
    return situacao, linhas


def secao_banda(args):
    if not args.url_teste:
        return "NAO EXECUTADO", ["Informe --url-teste para medir o download."]
    lidos, segundos = medir_download(args.url_teste, args.teste_mb, args.timeout)
    if lidos == 0 or segundos <= 0:
        return "ERRO", ["Nenhum dado foi recebido no teste."]
    mbps = lidos * 8 / segundos / 1_000_000
    linhas = [f"Baixado: {lidos / 1024 / 1024:.2f} MB em {segundos:.2f} s",
              f"Velocidade aproximada: {mbps:.1f} Mbps"]
    if lidos < 1024 * 1024:
        linhas.append("Amostra pequena (menos de 1 MB): o valor pode ser impreciso.")
    situacao = "OK"
    if args.banda_minima is not None and mbps < args.banda_minima:
        situacao = "ALERTA"
        linhas.append(f"Abaixo do minimo esperado ({args.banda_minima:g} Mbps).")
    return situacao, linhas


SECOES = (
    ("1. SISTEMA E MEMORIA", secao_sistema),
    ("2. ESPACO EM DISCO", secao_discos),
    ("3. SAUDE REPORTADA DOS DISCOS", secao_saude_discos),
    ("4. FIREWALL DO WINDOWS", secao_firewall),
    ("5. TESTE DE DOWNLOAD", secao_banda),
)


# 5. Apresentacao e fluxo principal.
def gerar_relatorio(args):
    resultados = []
    print("=" * 78)
    print("SCRIPT 020 - RELATORIO CONSOLIDADO DO WINDOWS")
    print("=" * 78)
    print(f"Momento da coleta: "
          f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
    for titulo, funcao in SECOES:
        try:
            situacao, linhas = funcao(args)
        except Exception as erro:
            # A falha de uma secao nao impede as demais.
            situacao, linhas = "ERRO", [f"{type(erro).__name__}: {erro}"]
        resultados.append((titulo, situacao))
        print("-" * 78)
        print(f"{titulo} [{situacao}]")
        for linha in linhas:
            print(f"  {linha}")

    print("=" * 78)
    print("RESUMO")
    for titulo, situacao in resultados:
        print(f"  {situacao:<14}{titulo}")
    print("Relatorio concluido.")
    print("OK nao e garantia completa do ambiente. Revise o nome do computador "
          "antes de compartilhar.")
    return resultados


def main():
    try:
        if sys.platform != "win32":
            print("ERRO: este script foi feito para Windows.", file=sys.stderr)
            return 1
        args = ler_argumentos()
        resultados = gerar_relatorio(args)
        if any(situacao in ("ALERTA", "ERRO") for _, situacao in resultados):
            return 2
        return 0
    except Exception as erro:
        print(
            f"ERRO: relatorio nao concluido. {type(erro).__name__}: {erro}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
