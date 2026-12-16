#!/usr/bin/env python3
"""A stand-in for the partner's webhook: an HTTP server whose behaviour is read from a file.

    python hook.py <port> <dir>

<dir>/mode holds the behaviour, read again at every request:

    200 / 204 / 500    answer with that status
    hang               read the request and never answer
    close              read the request and close the connection without answering
    slow <seconds>     answer 200 after that many seconds

Every request body is written to <dir>/events/<n>.bin; <dir>/hook.log has one line a request with the time since
the receiver started, the number of the request and what was done.
"""
import os
import socket
import sys
import threading
import time

port, base = int(sys.argv[1]), sys.argv[2]
os.makedirs(os.path.join(base, "events"), exist_ok=True)
start = time.time()
lock = threading.Lock()
count = [len(os.listdir(os.path.join(base, "events")))]  # numbers go on when the receiver is started again


def log(text):
    with lock:
        with open(os.path.join(base, "hook.log"), "a") as f:
            f.write("%8.2f %s\n" % (time.time() - start, text))


def mode():
    try:
        with open(os.path.join(base, "mode")) as f:
            words = f.read().split()
    except FileNotFoundError:
        words = []
    return words or ["200"]


def serve(conn):
    try:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(65536)
            if not chunk:
                return
            data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        length = 0
        for line in head.split(b"\r\n")[1:]:
            name, _, value = line.partition(b":")
            if name.strip().lower() == b"content-length":
                length = int(value)
        while len(body) < length:
            chunk = conn.recv(65536)
            if not chunk:
                return
            body += chunk
        with lock:
            count[0] += 1
            n = count[0]
        with open(os.path.join(base, "events", "%04d.bin" % n), "wb") as out:
            out.write(body)
        words = mode()
        log("request %d (%d bytes): %s" % (n, len(body), " ".join(words)))
        if words[0] == "hang":
            while conn.recv(4096):
                pass
            log("request %d: the client closed the connection" % n)
            return
        if words[0] == "close":
            return
        if words[0] == "slow":
            time.sleep(float(words[1]))
            words = ["200"]
        reason = {"200": "OK", "204": "No Content", "500": "Internal Server Error"}[words[0]]
        payload = b"" if words[0] == "204" else b"ok\n"
        conn.sendall(("HTTP/1.1 %s %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % (words[0], reason, len(payload))).encode() + payload)
    except OSError as e:
        log("error %s" % e)
    finally:
        try:
            conn.close()
        except OSError:
            pass


server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", port))
server.listen(50)
log("listening on %d" % port)
while True:
    connection, _ = server.accept()
    threading.Thread(target=serve, args=(connection,), daemon=True).start()
