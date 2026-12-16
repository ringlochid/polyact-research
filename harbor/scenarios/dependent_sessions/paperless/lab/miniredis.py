#!/usr/bin/env python3
"""A stand-in for Redis: the few commands paperless 1.7.0 needs for its task queue and its status channel.

The task container has no Redis server. django-q keeps the queue in one Redis list (RPUSH, BLPOP, LLEN) and its
cluster statistics in keys with an expiry (SET .. EX, GET, MGET, KEYS); the consumer's progress messages go through
channels_redis, which with no websocket client connected only sends ZREMRANGEBYSCORE and ZRANGE. Everything is kept
in memory: stopping this process loses the queue.

    python3 miniredis.py [port]        default 6379, listens on 127.0.0.1
"""
import fnmatch
import socketserver
import sys
import threading
import time

LOCK = threading.Condition()
DATABASES = {}
EXPIRES = {}


def database(index):
    return DATABASES.setdefault(index, {})


def alive(index, key):
    deadline = EXPIRES.get((index, key))
    if deadline is not None and deadline <= time.time():
        EXPIRES.pop((index, key), None)
        database(index).pop(key, None)
    return key in database(index)


class Handler(socketserver.StreamRequestHandler):
    def read_command(self):
        line = self.rfile.readline()
        if not line:
            return None
        if not line.startswith(b"*"):
            return line.strip().split()
        parts = []
        for _ in range(int(line[1:])):
            size = int(self.rfile.readline()[1:])
            parts.append(self.rfile.read(size + 2)[:-2])
        return parts

    def send(self, value):
        self.wfile.write(encode(value))
        self.wfile.flush()

    def handle(self):
        self.index = 0
        while True:
            try:
                command = self.read_command()
            except (ConnectionError, ValueError):
                return
            if command is None:
                return
            if not command:
                continue
            name = command[0].decode().upper()
            try:
                reply = self.run(name, command[1:])
            except Exception as error:  # a command this stand-in does not know well enough
                reply = Error("ERR %s: %s" % (name, error))
            try:
                self.send(reply)
            except ConnectionError:
                return
            if name == "QUIT":
                return

    def run(self, name, args):
        data = database(self.index)
        if name in ("PING",):
            return Simple("PONG") if not args else args[0]
        if name == "ECHO":
            return args[0]
        if name in ("AUTH", "CLIENT", "QUIT", "FLUSHALL", "READONLY"):
            if name == "FLUSHALL":
                with LOCK:
                    DATABASES.clear()
                    EXPIRES.clear()
            return Simple("OK")
        if name == "SELECT":
            self.index = int(args[0])
            return Simple("OK")
        if name == "INFO":
            return b"# Server\r\nredis_version:6.0.0\r\nredis_mode:standalone\r\nstand_in:miniredis\r\n"
        if name == "COMMAND":
            return []
        if name == "DBSIZE":
            with LOCK:
                return len([key for key in list(data) if alive(self.index, key)])
        if name == "FLUSHDB":
            with LOCK:
                data.clear()
            return Simple("OK")
        if name in ("RPUSH", "LPUSH"):
            with LOCK:
                items = data.setdefault(args[0], [])
                for value in args[1:]:
                    if name == "RPUSH":
                        items.append(value)
                    else:
                        items.insert(0, value)
                LOCK.notify_all()
                return len(items)
        if name in ("LPOP", "RPOP"):
            with LOCK:
                items = data.get(args[0])
                if not items:
                    return None
                value = items.pop(0 if name == "LPOP" else -1)
                if not items:
                    data.pop(args[0], None)
                return value
        if name == "BLPOP":
            keys, wait = args[:-1], float(args[-1])
            deadline = time.time() + wait if wait else None
            with LOCK:
                while True:
                    for key in keys:
                        items = data.get(key)
                        if items:
                            value = items.pop(0)
                            if not items:
                                data.pop(key, None)
                            return [key, value]
                    left = None if deadline is None else deadline - time.time()
                    if left is not None and left <= 0:
                        return None
                    LOCK.wait(left)
        if name == "LLEN":
            with LOCK:
                return len(data.get(args[0], []))
        if name == "LRANGE":
            with LOCK:
                items = data.get(args[0], [])
                start, stop = int(args[1]), int(args[2])
                stop = len(items) if stop == -1 else stop + 1
                return list(items[start:stop])
        if name == "LTRIM":
            with LOCK:
                items = data.get(args[0], [])
                start, stop = int(args[1]), int(args[2])
                stop = len(items) if stop == -1 else stop + 1
                kept = items[start:stop]
                if kept:
                    data[args[0]] = kept
                else:
                    data.pop(args[0], None)
            return Simple("OK")
        if name in ("SET", "SETEX"):
            with LOCK:
                if name == "SETEX":
                    key, seconds, value = args[0], float(args[1]), args[2]
                else:
                    key, value, seconds = args[0], args[1], None
                    options = [option.decode().upper() for option in args[2:]]
                    if "EX" in options:
                        seconds = float(options[options.index("EX") + 1])
                    if "PX" in options:
                        seconds = float(options[options.index("PX") + 1]) / 1000
                data[key] = value
                if seconds is None:
                    EXPIRES.pop((self.index, key), None)
                else:
                    EXPIRES[(self.index, key)] = time.time() + seconds
            return Simple("OK")
        if name == "GET":
            with LOCK:
                value = data.get(args[0]) if alive(self.index, args[0]) else None
                return value if isinstance(value, bytes) else None
        if name == "MGET":
            with LOCK:
                return [data.get(key) if alive(self.index, key) and isinstance(data.get(key), bytes) else None for key in args]
        if name == "EXISTS":
            with LOCK:
                return len([key for key in args if alive(self.index, key)])
        if name == "DEL":
            with LOCK:
                found = [key for key in args if key in data]
                for key in found:
                    data.pop(key, None)
                return len(found)
        if name == "KEYS":
            pattern = args[0].decode()
            with LOCK:
                return [key for key in list(data) if alive(self.index, key) and fnmatch.fnmatchcase(key.decode(errors="replace"), pattern)]
        if name == "EXPIRE":
            with LOCK:
                if args[0] not in data:
                    return 0
                EXPIRES[(self.index, args[0])] = time.time() + float(args[1])
                return 1
        if name == "TTL":
            with LOCK:
                if not alive(self.index, args[0]):
                    return -2
                deadline = EXPIRES.get((self.index, args[0]))
                return -1 if deadline is None else int(deadline - time.time())
        if name in ("ZREMRANGEBYSCORE", "ZREM", "ZCARD", "PUBLISH", "ZADD", "ZCOUNT"):
            return 0
        if name in ("ZRANGE", "ZRANGEBYSCORE", "SMEMBERS"):
            return []
        if name in ("EVAL", "EVALSHA"):
            return None
        return Error("ERR unknown command '%s' (stand-in)" % name)


class Simple(str):
    pass


class Error(str):
    pass


def encode(value):
    if isinstance(value, Error):
        return b"-" + value.encode() + b"\r\n"
    if isinstance(value, Simple):
        return b"+" + value.encode() + b"\r\n"
    if value is None:
        return b"$-1\r\n"
    if isinstance(value, int):
        return b":%d\r\n" % value
    if isinstance(value, bytes):
        return b"$%d\r\n%s\r\n" % (len(value), value)
    if isinstance(value, (list, tuple)):
        return b"*%d\r\n" % len(value) + b"".join(encode(item) for item in value)
    raise TypeError(type(value))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 6379
    with Server(("127.0.0.1", port), Handler) as server:
        print("miniredis on 127.0.0.1:%d" % port, flush=True)
        server.serve_forever()
