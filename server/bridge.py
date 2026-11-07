"""TLS front end for the loopback-only DCS Lua hook.

This process terminates TLS for remote pilot clients and forwards the framed
control protocol to the DCS hook on 127.0.0.1. It intentionally does not parse
or authorize commands; the DCS hook authenticates each pilot token and binds it
to a live DCS UCID before invoking the mission API.
"""

from __future__ import annotations

import argparse
import logging
import socket
import ssl
import threading

LOG = logging.getLogger("growler_bridge")
MAX_CLIENTS = 64
_slots = threading.BoundedSemaphore(MAX_CLIENTS)


def _pipe(source: socket.socket, destination: socket.socket) -> None:
    try:
        while True:
            chunk = source.recv(65536)
            if not chunk:
                break
            destination.sendall(chunk)
    except (ConnectionError, OSError, ssl.SSLError):
        pass
    finally:
        try:
            destination.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def _serve_client(raw_client: socket.socket, context: ssl.SSLContext,
                  relay_host: str, relay_port: int) -> None:
    local: socket.socket | None = None
    secure: ssl.SSLSocket | None = None
    try:
        raw_client.settimeout(10)
        secure = context.wrap_socket(raw_client, server_side=True)
        local = socket.create_connection((relay_host, relay_port), timeout=3)
        secure.settimeout(None)
        local.settimeout(None)

        up = threading.Thread(target=_pipe, args=(secure, local), daemon=True)
        down = threading.Thread(target=_pipe, args=(local, secure), daemon=True)
        up.start()
        down.start()
        up.join()
        down.join()
    except (ConnectionError, OSError, ssl.SSLError) as exc:
        LOG.info("Client bridge closed: %s", exc)
    finally:
        for connection in (secure, local, raw_client):
            if connection is not None:
                try:
                    connection.close()
                except OSError:
                    pass
        _slots.release()


def main(argv=None, *, stop_event=None) -> None:
    parser = argparse.ArgumentParser(description="TLS relay for Growler DCS controls")
    parser.add_argument("--bind", default="0.0.0.0", help="public interface to bind")
    parser.add_argument("--port", type=int, default=44321, help="public TLS port")
    parser.add_argument("--relay-host", default="127.0.0.1", help="DCS hook host")
    parser.add_argument("--relay-port", type=int, default=44322, help="DCS hook port")
    parser.add_argument("--cert", required=True, help="TLS certificate PEM chain")
    parser.add_argument("--key", required=True, help="TLS private key PEM")
    args = parser.parse_args(argv)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=args.cert, keyfile=args.key)

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind((args.bind, args.port))
    listener.listen(MAX_CLIENTS)
    if stop_event is not None:
        listener.settimeout(0.5)
    LOG.info("TLS listener %s:%d -> %s:%d", args.bind, args.port,
             args.relay_host, args.relay_port)

    try:
        while stop_event is None or not stop_event.is_set():
            try:
                client, address = listener.accept()
            except TimeoutError:
                continue
            if not _slots.acquire(blocking=False):
                LOG.warning("Rejected connection from %s: client limit reached", address)
                client.close()
                continue
            threading.Thread(
                target=_serve_client,
                args=(client, context, args.relay_host, args.relay_port),
                daemon=True,
            ).start()
    finally:
        listener.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
