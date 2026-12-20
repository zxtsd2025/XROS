#!/usr/bin/env python3
"""向 QEMU HMP unix socket 发送一条命令并打印响应。"""
import socket
import sys
import time

sock_path = sys.argv[1]
cmd = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "info status"
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(15)
s.connect(sock_path)
time.sleep(0.3)
try:
    s.recv(65536)
except Exception:
    pass
s.sendall((cmd + "\n").encode())
time.sleep(0.8)
chunks = []
s.settimeout(2)
try:
    while True:
        data = s.recv(65536)
        if not data:
            break
        chunks.append(data)
        if b"(qemu)" in data:
            break
except Exception:
    pass
sys.stdout.write(b"".join(chunks).decode("utf-8", "replace"))
s.close()
