"""Minimal TCP client for the FakeIoT device console (Windows has no telnet by default).

    python console.py                 connect to 127.0.0.1:2300 (run_all.py)
    python console.py --port 2302     connect to a single company (company2/run.py)

Inside:  devices [filter]   connect <device-id or IP>   (device shell: help, status, show, set, send, ...)   exit   quit
"""
import argparse
import socket
import sys
import threading


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=2300)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        s = socket.create_connection((a.host, a.port), timeout=5)
    except OSError as e:
        print(f"Cannot connect to {a.host}:{a.port} - is the simulation running? ({e})")
        return
    s.settimeout(None)

    def reader():
        while True:
            try:
                data = s.recv(65536)
            except OSError:
                break
            if not data:
                break
            sys.stdout.write(data.decode("utf-8", "replace").replace("\r\n", "\n"))
            sys.stdout.flush()
        print("\n[disconnected]")

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    try:
        for line in sys.stdin:
            if not t.is_alive():
                break
            s.sendall(line.encode("utf-8"))
            if line.strip() in ("quit", "bye"):
                break
        s.shutdown(socket.SHUT_WR)      # let the server finish answering, then it closes
        t.join(timeout=10)
    except (KeyboardInterrupt, OSError):
        pass
    finally:
        s.close()


if __name__ == "__main__":
    main()
