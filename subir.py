"""Sobe os 3 servidores e o balanceador de uma vez.

Uso:
    python subir.py

Faz o mesmo que abrir 4 terminais:
    python servidor.py --id 1
    python servidor.py --id 2
    python servidor.py --id 3
    python balanceador.py

Para encerrar tudo, aperte Ctrl+C. O ngrok continua separado: em outro terminal,
rode `ngrok start quiz` depois que tudo estiver no ar.
"""

from __future__ import annotations

import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
BANCO = PASTA / "banco" / "quiz.db"

IDS_SERVIDORES = [1, 2, 3]
PORTA_BALANCEADOR = 50050
TEMPO_PARA_SUBIR_S = 15  # quanto esperar as portas abrirem


def porta_do_servidor(id_servidor: int) -> int:
    return 50050 + id_servidor  # a mesma regra do servidor.py


def porta_aberta(porta: int) -> bool:
    """True se alguém já está escutando nessa porta."""
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=0.5):
            return True
    except OSError:
        return False


def iniciar(nome: str, argumentos: list[str], porta: int):
    """Inicia um processo com o mesmo Python deste script (o do .venv, se estiver ativo).

    Devolve (nome, processo, porta). A saída do processo aparece neste terminal.
    """
    processo = subprocess.Popen([sys.executable] + argumentos, cwd=PASTA)
    return (nome, processo, porta)


def esperar_no_ar(processos) -> bool:
    """Espera todas as portas abrirem. False se algum processo parar ou o tempo acabar."""
    limite = time.time() + TEMPO_PARA_SUBIR_S
    while time.time() < limite:
        todas_abertas = True
        for nome, processo, porta in processos:
            if processo.poll() is not None:
                print(f"O {nome} parou antes de subir (código {processo.returncode}). Veja a mensagem acima.")
                return False
            if not porta_aberta(porta):
                todas_abertas = False
        if todas_abertas:
            return True
        time.sleep(0.3)
    print(f"Passaram {TEMPO_PARA_SUBIR_S} s e nem todas as portas abriram.")
    return False


def ao_receber_sinal_de_encerramento(numero, quadro):
    """Trata `kill` e fechar o terminal como se fosse Ctrl+C, para encerrar os filhos."""
    raise KeyboardInterrupt


def encerrar(processos) -> None:
    """Pede para cada processo parar e, se algum não parar em 5 s, força."""
    for nome, processo, porta in processos:
        if processo.poll() is None:
            processo.terminate()
    for nome, processo, porta in processos:
        try:
            processo.wait(timeout=5)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait()


def main() -> int:
    if not BANCO.exists():
        print(f"Banco não encontrado em {BANCO}.")
        print("Crie com: python banco/criar_banco.py")
        return 1

    # Se alguma porta já responde, tem outro servidor ou balanceador rodando.
    portas = [PORTA_BALANCEADOR]
    for id_servidor in IDS_SERVIDORES:
        portas.append(porta_do_servidor(id_servidor))
    for porta in portas:
        if porta_aberta(porta):
            print(f"A porta {porta} já está em uso. Feche o que estiver rodando (outro subir.py, servidor ou balanceador) e tente de novo.")
            return 1

    signal.signal(signal.SIGTERM, ao_receber_sinal_de_encerramento)
    if hasattr(signal, "SIGHUP"):  # não existe no Windows
        signal.signal(signal.SIGHUP, ao_receber_sinal_de_encerramento)

    processos = []
    for id_servidor in IDS_SERVIDORES:
        processos.append(iniciar(f"servidor {id_servidor}",
                                 ["servidor.py", "--id", str(id_servidor)],
                                 porta_do_servidor(id_servidor)))
    processos.append(iniciar("balanceador", ["balanceador.py"], PORTA_BALANCEADOR))

    try:
        if not esperar_no_ar(processos):
            return 1

        print()
        print("Tudo no ar (só aceita conexões desta máquina):")
        print(f"  balanceador  127.0.0.1:{PORTA_BALANCEADOR}")
        for id_servidor in IDS_SERVIDORES:
            print(f"  servidor {id_servidor}   127.0.0.1:{porta_do_servidor(id_servidor)}")
        print("Cliente local:  python cliente.py")
        print("Acesso externo: em outro terminal, rode  ngrok start quiz")
        print("Ctrl+C encerra tudo.")
        print()

        # Fica vigiando: se um processo cair, encerra o resto para não ficar pela metade.
        while True:
            time.sleep(1)
            for nome, processo, porta in processos:
                if processo.poll() is not None:
                    print(f"O {nome} parou (código {processo.returncode}). Encerrando o resto.")
                    return 1
    except KeyboardInterrupt:
        print("\nEncerrando...")
    finally:
        encerrar(processos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
