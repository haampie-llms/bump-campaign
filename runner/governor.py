#!/usr/bin/env python3
"""Run a command under a FIFO jobserver whose tokens are withheld under memory pressure.

Spack attaches to the jobserver it finds in MAKEFLAGS, and so do make >= 4.4, ninja >= 1.13 and
cargo. While the cgroup is under memory pressure the governor takes free tokens out of the FIFO
so that no new compile jobs start. It returns them one at a time once the pressure is gone.
Running jobs are not affected; the container's memory.high/memory.max bound those.

Pressure = max(PSI "some" avg10 / psi_high, memory.current / (frac * memory.high)).
Usage: governor.py [-j N] [--log FILE] -- command...
"""
import argparse
import re
import os
import subprocess
import sys
import tempfile
import time

CG = "/sys/fs/cgroup"


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def limit():
    for name in ("memory.high", "memory.max"):
        v = read(os.path.join(CG, name)).strip()
        if v and v != "max":
            return int(v)
    return None


def psi_some_avg10():
    for line in read(os.path.join(CG, "memory.pressure")).splitlines():
        if line.startswith("some"):
            return float(line.split()[1].split("=")[1])
    return 0.0


def oom_kills():
    for line in read(os.path.join(CG, "memory.events")).splitlines():
        if line.startswith("oom_kill "):
            return int(line.split()[1])
    return 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-j", type=int, default=os.cpu_count())
    p.add_argument("--psi-high", type=float, default=5.0)
    p.add_argument("--mem-frac", type=float, default=0.85)
    p.add_argument("--log", default=None)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    a = p.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    log = open(a.log, "a", buffering=1) if a.log else sys.stderr

    def say(msg):
        log.write("%s [%d] %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), os.getpid(), msg))

    d = tempfile.mkdtemp(prefix="jobserver-")
    fifo = os.path.join(d, "fifo")
    os.mkfifo(fifo, 0o600)
    r = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    w = os.open(fifo, os.O_WRONLY)
    os.write(w, b"+" * (a.j - 1))  # the first job's token is implicit

    env = dict(os.environ)
    env["MAKEFLAGS"] = " -j%d --jobserver-auth=fifo:%s" % (a.j, fifo)
    proc = subprocess.Popen(cmd, env=env)

    lim, held, ooms, calm_since = limit(), 0, oom_kills(), time.time()
    say("start -j%d limit=%s cmd=%s" % (a.j, lim, " ".join(cmd)))
    while proc.poll() is None:
        time.sleep(1)
        cur = int(read(os.path.join(CG, "memory.current")) or 0)
        # page cache that can be dropped is not memory pressure: count current minus inactive_file
        m = re.search(r"^inactive_file (\d+)$", read(os.path.join(CG, "memory.stat")), re.M)
        cur -= int(m.group(1)) if m else 0
        pressure = psi_some_avg10() / a.psi_high
        if lim:
            pressure = max(pressure, cur / (a.mem_frac * lim))
        if pressure >= 1.0 and held < a.j - 1:
            try:
                got = len(os.read(r, 2))
            except BlockingIOError:
                got = 0
            if got:
                held += got
                say("withhold +%d (held=%d) pressure=%.2f current=%.1fG" % (got, held, pressure, cur / 2**30))
            calm_since = time.time()
        elif pressure < 0.6 and held and time.time() - calm_since > 5:
            os.write(w, b"+")
            held -= 1
            calm_since = time.time()
            say("release (held=%d) pressure=%.2f" % (held, pressure))
        n = oom_kills()
        if n != ooms:
            say("OOM_KILL count %d -> %d" % (ooms, n))
            ooms = n
    if held:
        os.write(w, b"+" * held)
    say("exit %d" % proc.returncode)
    sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
