import os, spack.sandbox
sb = spack.sandbox.get_sandbox()
sb.allow_read("/")
sb.allow_write("/tmpbuild")
sb.apply(block_network=True)
open("/tmpbuild/sandbox-ok", "w").write("x")
try:
    open("/store/sandbox-escape", "w").write("x"); print("FAIL: wrote outside allowed paths")
except PermissionError as e:
    print("ok: write outside blocked:", e)
import socket
try:
    socket.create_connection(("1.1.1.1", 443), timeout=3); print("FAIL: network allowed")
except OSError as e:
    print("ok: network blocked:", e)
