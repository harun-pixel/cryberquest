import json
import multiprocessing
import os
import socket
import subprocess
import threading
import time


def attempt(label, fn):
    try:
        value = fn()
        return {"label": label, "ok": True, "value": value}
    except OSError as exc:
        return {"label": label, "ok": False, "exception": type(exc).__name__, "errno": exc.errno, "message": str(exc)}
    except Exception as exc:
        return {"label": label, "ok": False, "exception": type(exc).__name__, "message": str(exc)}


def child_server(queue):
    result = {"pid": os.getpid()}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.settimeout(5)
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            result["address"] = server.getsockname()
            queue.put(result)
            conn, _ = server.accept()
            conn.close()
            result["accepted"] = True
    except OSError as exc:
        result.update({"accepted": False, "exception": type(exc).__name__, "errno": exc.errno, "message": str(exc)})
        queue.put(result)


def main():
    print(json.dumps({
        "pid": os.getpid(),
        "python": os.sys.executable,
        "version": os.sys.version,
        "proxy": {key: value for key, value in os.environ.items() if "proxy" in key.lower()},
        "socket_creation": attempt("socket_creation", lambda: str(socket.socket(socket.AF_INET, socket.SOCK_STREAM))),
    }, indent=2, default=str), flush=True)

    results = []
    for label, address in [
        ("bind_ephemeral", ("127.0.0.1", 0)),
        ("bind_5000", ("127.0.0.1", 5000)),
        ("bind_localhost_ephemeral", ("localhost", 0)),
    ]:
        def run_bind(address=address):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
                server.settimeout(5)
                server.bind(address)
                result = {"bound": server.getsockname()}
                server.listen(1)
                result["listening"] = True
                if address[1] == 0:
                    received = []
                    def accept_once():
                        try:
                            conn, _ = server.accept()
                            received.append(True)
                            conn.close()
                        except Exception as exc:
                            received.append(type(exc).__name__)
                    thread = threading.Thread(target=accept_once)
                    thread.start()
                    with socket.create_connection(server.getsockname(), timeout=3):
                        pass
                    thread.join(3)
                    result["accepted"] = received
                return result
        results.append(attempt(label, run_bind))

    queue = multiprocessing.Queue()
    process = multiprocessing.Process(target=child_server, args=(queue,))
    process.start()
    child = queue.get(timeout=5)
    if child.get("address"):
        child["client"] = attempt("two_process_connect", lambda: (socket.create_connection(tuple(child["address"]), timeout=3).close() or True))
    process.join(5)
    child["exitcode"] = process.exitcode
    print(json.dumps({"single_process": results, "two_process": child}, indent=2, default=str), flush=True)


if __name__ == "__main__":
    main()
