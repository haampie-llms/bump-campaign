#!/usr/bin/env python3
"""Live dashboard for the version-bump campaign.

Run: ~/bump-campaign/runner/dash.sh   (Ctrl-C to quit; --once renders a single frame)

Also reports overall progress to the terminal tab/taskbar with OSC 9;4, and links build logs
with OSC 8 (file:// URLs).
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

from rich import box
from rich.columns import Columns
from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

HOME = os.path.expanduser("~")
B = os.environ.get("CAMPAIGN_DIR", os.path.join(HOME, "bump-campaign"))
LOGS = os.path.join(B, "logs")
REPO = os.environ.get("SPACK_PACKAGES_DIR", os.path.join(HOME, "spack-packages"))
FORK = os.environ.get("CAMPAIGN_FORK", "")
BASE = os.environ.get("CAMPAIGN_BASE", "develop")
INTEGRATION = os.environ.get("CAMPAIGN_INTEGRATION", "bump/integration")
BRANCH_PREFIX = os.environ.get("CAMPAIGN_BRANCH_PREFIX", "bump/")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
LINE = re.compile(r"^\[(.)\] (\w{7}) (\S+?)@(\S+) (.*?)(?: \(([^)]*)\))?$")
SPARK = "▁▂▃▄▅▆▇█"


def sh(*cmd, cwd=None, timeout=20):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def host_path(p):
    """Map a container path to the host."""
    for c, h in (("/stage", "stage"), ("/logs", "logs"), ("/store", "store"), ("/env", "env")):
        if p and p.startswith(c + "/"):
            return os.path.join(B, h, p[len(c) + 1 :])
    return p


def link(text, path, style=""):
    t = Text(text, style=style)
    if path:
        t.stylize("link file://" + host_path(path))
    return t


def human(n):
    for unit in ("B", "K", "M", "G"):
        if abs(n) < 1024 or unit == "G":
            return f"{n:.1f}{unit}" if unit == "G" else f"{n:.0f}{unit}"
        n /= 1024.0


def bar(frac, width, color="green", marks=()):
    """A bar with optional (fraction, char, style) markers."""
    filled = int(round(frac * width))
    cells = [("━", color) if i < filled else ("─", "dim") for i in range(width)]
    for f, ch, st in marks:
        i = min(width - 1, max(0, int(round(f * width)) - 1))
        cells[i] = (ch, st)
    t = Text()
    for ch, st in cells:
        t.append(ch, style=st)
    return t


class Slow:
    """Values that are expensive to compute, refreshed in a background thread."""

    def __init__(self):
        self.prs = []
        self.pr_pkgs = {}
        self.pending = {}
        self.lock = threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                self.refresh()
            except Exception:
                pass
            time.sleep(60)

    def refresh(self):
        prs = []
        pr_pkgs = {}
        if FORK:
            out = sh("gh", "pr", "list", "--repo", FORK, "--state", "open", "--json",
                     "number,headRefName,isDraft,title", timeout=30)
            prs = [p for p in json.loads(out or "[]") if p["headRefName"].startswith(BRANCH_PREFIX)]
            for p in prs:
                names = sh("git", "diff", "--name-only", f"{BASE}...{p['headRefName']}", cwd=REPO)
                for f in names.split():
                    parts = f.split("/")
                    if len(parts) > 4 and parts[3] == "packages":
                        pr_pkgs[parts[4].replace("_", "-")] = p["number"]
        pending = {}
        wts = sh("git", "worktree", "list", "--porcelain", cwd=REPO)
        for wt in re.findall(r"^worktree (.*(?:claude/worktrees|bump-campaign/wt)/.*)$", wts, re.M):
            br = sh("git", "-C", wt, "rev-parse", "--abbrev-ref", "HEAD").strip()
            cherry = sh("git", "cherry", INTEGRATION, br, BASE, cwd=REPO)
            shas = [l.split()[1] for l in cherry.splitlines() if l.startswith("+")]
            if shas:
                subj = [sh("git", "log", "-1", "--format=%s", s, cwd=REPO).strip() for s in shas]
                pending[br.replace("worktree-agent-", "agent ")[:16]] = subj
        with self.lock:
            self.prs, self.pr_pkgs, self.pending = prs, pr_pkgs, pending


class State:
    def __init__(self):
        self.load_hist = collections.deque(maxlen=60)
        self.cg = None
        self.runner = ("?", 0.0)
        self.cache = {}
        self.busy = (True, 0.0)  # (spack concretize/install running, checked at)
        self.idle_since = None

    def cached_json(self, path):
        try:
            m = os.path.getmtime(path)
        except OSError:
            return None
        hit = self.cache.get(path)
        if hit and hit[0] == m:
            return hit[1]
        try:
            data = json.loads(read(path))
        except ValueError:
            return hit[1] if hit else None
        self.cache[path] = (m, data)
        return data

    def runner_status(self):
        if time.time() - self.runner[1] > 5:
            st = sh("podman", "ps", "--filter", "name=^bump-runner$", "--format", "{{.Status}}").strip()
            if st and not self.cg:
                cg = sh("podman", "inspect", "bump-runner", "--format", "{{.State.CgroupPath}}").strip()
                self.cg = "/sys/fs/cgroup" + cg if cg else None
            if not st:
                self.cg = None
            self.runner = (st or "down", time.time())
        return self.runner[0]

    def spack_busy(self):
        """True if a spack concretize or install runs in the runner container (checked every 10s)."""
        if time.time() - self.busy[1] > 10:
            out = sh("podman", "exec", "bump-runner", "pgrep", "-f", "spack (--color=always )?-e /env (concretize|install)")
            self.busy = (bool(out.strip()), time.time())
        return self.busy[0]

    def cgroup(self):
        if not self.cg:
            return {}
        r = lambda n: read(os.path.join(self.cg, n)).strip()
        d = {}
        for k in ("memory.current", "memory.high", "memory.max", "memory.swap.current"):
            v = r(k)
            d[k] = int(v) if v.isdigit() else None
        m = re.search(r"some avg10=([\d.]+)", r("memory.pressure"))
        d["psi"] = float(m.group(1)) if m else 0.0
        m = re.search(r"oom_kill (\d+)", r("memory.events"))
        d["oom"] = int(m.group(1)) if m else 0
        return d


def governor():
    """Tokens held summed over running governors (lines tagged [pid]; untagged = legacy)."""
    lines = read(os.path.join(LOGS, "governor.log")).splitlines()[-2000:]
    held, alive, withholds, last_event = {}, {}, 0, ""
    for l in lines:
        m = re.match(r"\S+ \[(\d+)\] (.*)", l)
        pid, msg = (m.group(1), m.group(2)) if m else ("legacy", l[20:])
        if msg.startswith("start "):
            held[pid], alive[pid] = 0, True
        elif msg.startswith("exit "):
            alive[pid] = False
        h = re.search(r"held=(\d+)", msg)
        if h:
            held[pid] = int(h.group(1))
        if "withhold" in msg:
            withholds += 1
        if "withhold" in msg or "OOM" in msg or "release" in msg:
            last_event = l
    total = sum(v for k, v in held.items() if alive.get(k, True))
    return total, withholds, last_event


def install_log():
    logs = sorted(glob.glob(os.path.join(LOGS, "install-*.log")))
    if not logs:
        return None, {}, []
    live = {os.path.basename(f)[:-4] for f in glob.glob(os.path.join(LOGS, "inflight", "*.txt"))}
    paths = [f for f in logs if os.path.basename(f)[8:-4] in live] or logs[-1:]
    if logs[-1] not in paths:
        paths.append(logs[-1])
    builds, events = {}, []
    for path in paths:
        for raw in read(path).splitlines():
            m = LINE.match(ANSI.sub("", raw).strip())
            if not m:
                continue
            st, h, name, ver, rest, el = m.groups()
            builds[h] = (st, name, ver, rest, el)
            if st in "+x":
                logp = rest.split("failed: ", 1)[1] if "failed: " in rest else None
                events.append((st, name, ver, el, logp))
    return logs[-1], builds, events


def known_failures(state):
    """Failed builds (any node, any pass) whose hash is still in the lockfile and not installed:
    these fail again until their recipe changes."""
    lock = state.cached_json(os.path.join(B, "env", "spack.lock"))
    db = state.cached_json(os.path.join(B, "store", ".spack-db", "index.json"))
    if not lock or not db:
        return []
    inst = db["database"]["installs"]
    short = {}
    for h in lock["concrete_specs"]:
        if not inst.get(h, {}).get("installed"):
            short[h[:7]] = h
    out = {}
    for f in sorted(glob.glob(os.path.join(LOGS, "install-*.log"))):
        for raw in read(f).splitlines():
            m = LINE.match(ANSI.sub("", raw).strip())
            if m and m.group(1) == "x" and m.group(2) in short:
                rest = m.group(5)
                out[m.group(2)] = (m.group(3), m.group(4), rest.split("failed: ", 1)[1] if "failed: " in rest else None)
    return [(h, n, v, lg) for h, (n, v, lg) in out.items()]


def nodes(state):
    lock = state.cached_json(os.path.join(B, "env", "spack.lock"))
    db = state.cached_json(os.path.join(B, "store", ".spack-db", "index.json"))
    if not lock or not db:
        return 0, 0, 0
    inst = db["database"]["installs"]
    specs = lock["concrete_specs"]
    own = [h for h, n in specs.items() if not n.get("external")]
    done = sum(1 for h in own if inst.get(h, {}).get("installed"))
    return done, len(own), len(specs) - len(own)


def roots(state):
    st = state.cached_json(os.path.join(LOGS, "status.json")) or {}
    env = read(os.path.join(B, "env", "spack.yaml"))
    block = re.search(r"^  specs:\n((?:  - .*\n)+)", env, re.M)
    specs = [l[4:].strip().strip("'\"") for l in block.group(1).splitlines()] if block else []
    lock = state.cached_json(os.path.join(B, "env", "spack.lock")) or {}
    lock_hash = {r["spec"]: r["hash"][:7] for r in lock.get("roots", [])}
    attempted = {h[:7] for h in read(os.path.join(LOGS, "attempted.txt")).split()}
    live = set()  # hashes of passes running right now (status.json only knows the last finished pass)
    for f in glob.glob(os.path.join(LOGS, "inflight", "*.txt")):
        live.update(h[:7] for h in read(f).split())
    out = []
    for s in specs:
        e = dict(st.get(s, {}))
        if e and lock_hash.get(s) != e.get("hash"):  # re-concretized since status.json was written
            e = {"hash": lock_hash.get(s)} if s in lock_hash else {}
        if e and e.get("hash") not in attempted:  # requeued since status.json was written
            e["attempted"] = False
        if e:
            e["inflight"] = e.get("hash") in live
        head = s.split(" ")[0]
        deps = re.findall(r" ([\^%]\S+)", s)
        name, _, ver = head.partition("@=")
        if deps:  # a dependent built against bumped versions: label it by what it tests
            ver = " ".join(d.replace("@=", " ") for d in deps)
        if e.get("installed"):
            kind = "ok"
        elif e.get("attempted") and e.get("failed") and not e.get("inflight"):
            kind = "fail"
        elif s in st:
            kind = "queued"
        else:
            kind = "new"
        log = None
        for f in e.get("failed", []) or []:
            if f.get("log"):
                log = f["log"]
                break
        key = deps[0][1:].split("@")[0] if deps else name
        out.append((name, ver or "", kind, e, log, key))
    return out


ICON = {"ok": ("✔", "green"), "fail": ("✘", "bold red"), "building": ("◐", "yellow"),
        "queued": ("·", "default"), "new": ("+", "dim")}


def render(state, slow, console):
    now = time.strftime("%H:%M:%S")
    runner = state.runner_status()
    la = read("/proc/loadavg").split()[:3]
    load1 = float(la[0]) if la else 0.0
    state.load_hist.append(load1)
    ncpu = os.cpu_count() or 1
    cg = state.cgroup()
    held, withholds, gov_last = governor()
    log_path, builds, events = install_log()
    done, total, ext = nodes(state)
    rts = roots(state)
    active = {h: b for h, b in builds.items() if b[0] == " "}
    active_nv = {(b[1], b[2]) for b in active.values()}
    for i, (name, ver, kind, e, logp, key) in enumerate(rts):
        if kind != "ok" and (name, ver) in active_nv:
            rts[i] = (name, ver, "building", e, logp, key)
    failed = [r for r in rts if r[2] == "fail"]
    kfail = known_failures(state)
    waiting = [r for r in rts if r[2] in ("queued", "new")]
    inflight = glob.glob(os.path.join(LOGS, "inflight", "*.txt"))
    idle = runner.startswith("Up") and waiting and not inflight and not state.spack_busy()
    if idle:
        state.idle_since = state.idle_since or time.time()
    else:
        state.idle_since = None
    stalled_for = time.time() - state.idle_since if state.idle_since else 0

    # ---- header
    up = runner.startswith("Up")
    head = Text()
    head.append(" spack bump campaign ", style="bold reverse")
    head.append("  runner ", style="dim")
    head.append(runner, style="" if up else "bold red")
    head.append(f"   {now}", style="dim")
    if kfail:
        head.append(f"   {len(kfail)} builds failing", style="bold red")
    if stalled_for > 180:
        head.append(f"   STALLED {int(stalled_for // 60)}m: {len(waiting)} roots waiting, nothing running",
                    style="bold reverse red")

    # ---- system
    sysg = Table.grid(padding=(0, 1))
    sysg.add_column(style="dim", width=8)
    sysg.add_column()
    hist = list(state.load_hist)
    spark = "".join(SPARK[min(7, int(v / ncpu * 7.99))] for v in hist)
    lt = Text(f"{la[0]} {la[1]} {la[2]}", style="bold")
    lt.append(f" /{ncpu}  ", style="dim")
    lt.append(spark)
    sysg.add_row("load", lt)
    cur, high, mx = cg.get("memory.current"), cg.get("memory.high"), cg.get("memory.max")
    if cur is not None and mx:
        frac = cur / mx
        color = "green" if not high or cur < 0.8 * high else ("yellow" if cur < high else "red")
        mt = bar(frac, 18, color, [(high / mx, "┃", "yellow")] if high else [])
        mt.append(f" {human(cur)} of {human(mx)}" + (f" (high {human(high)})" if high else ""), style="dim")
        sysg.add_row("memory", mt)
        sw = cg.get("memory.swap.current") or 0
        sysg.add_row("swap", Text(human(sw), style="yellow" if sw > 2**30 else "dim"))
        psi = cg.get("psi", 0.0)
        sysg.add_row("pressure", Text(f"{psi:.1f}% (some avg10)", style="red" if psi >= 10 else "dim"))
    else:
        sysg.add_row("memory", Text("runner not running", style="dim"))
    gt = Text(f"{held} tokens held", style="yellow" if held else "")
    gt.append(f"  {withholds} withholds", style="dim")
    oom = cg.get("oom", 0)
    if oom:
        gt.append(f"  {oom} OOM kills", style="bold red")
    sysg.add_row("governor", gt)
    if gov_last:
        sysg.add_row("", Text(gov_last[11:90], style="dim"))
    sys_panel = Panel(sysg, title="system", border_style="dim", box=box.ROUNDED)

    # ---- progress
    pg = Table.grid(padding=(0, 1))
    pg.add_column(style="dim", width=8)
    pg.add_column()
    frac = done / total if total else 0.0
    nt = bar(frac, 20, "default")
    nt.append(f" {done}/{total} ", style="bold")
    nt.append(f"{100 * frac:.0f}%", style="bold")
    nt.append(f"  (+{ext} external)", style="dim")
    pg.add_row("nodes", nt)
    bt_ = Text()
    bt_.append(f"◐ {len(active)} building   ", style="yellow")
    bt_.append(f"✘ {len(kfail)} failing   ", style="bold red" if kfail else "dim")
    bt_.append(f"· {total - done - len(active)} to build", style="dim")
    pg.add_row("builds", bt_)
    if kfail:
        kt = Text()
        for i, (h, n, v, lg) in enumerate(kfail[:6]):
            if i:
                kt.append(", ")
            kt.append_text(link(f"{n}@{v}", lg, "red underline"))
        if len(kfail) > 6:
            kt.append(f" +{len(kfail) - 6}", style="dim")
        pg.add_row("failing", kt)
    if log_path:
        pg.add_row("log", link(os.path.basename(log_path), log_path, "dim underline"))
    prog_panel = Panel(pg, title="progress", border_style="dim", box=box.ROUNDED)

    # ---- building now / recent
    bt = Table(box=None, show_header=True, header_style="dim", expand=True, pad_edge=False)
    bt.add_column("building", ratio=3)
    bt.add_column("phase", ratio=2)
    bt.add_column("t", justify="right", style="dim", ratio=1)
    for h, b in list(active.items())[-12:]:
        bt.add_row(Text.assemble(("◐ ", "yellow"), f"{b[1]}@{b[2]} ", (h, "dim")), b[3], b[4] or "")
    if not active:
        bt.add_row(Text("idle", style="dim"), "", "")
    ev = Table(box=None, show_header=True, header_style="dim", expand=True, pad_edge=False)
    ev.add_column("recent", ratio=4)
    ev.add_column("t", justify="right", style="dim", ratio=1)
    for st, name, ver, el, logp in events[-12:][::-1]:
        if st == "x":
            ev.add_row(Text.assemble(("✘ ", "bold red"), link(f"{name}@{ver}", logp, "underline")), el or "")
        else:
            ev.add_row(Text.assemble(("✔ ", "green"), f"{name}@{ver}"), el or "")

    # ---- roots grouped by PR
    with slow.lock:
        prs, pr_pkgs, pending = list(slow.prs), dict(slow.pr_pkgs), dict(slow.pending)
    groups = collections.OrderedDict()
    titles = {p["number"]: p for p in prs}
    for r in rts:
        key = pr_pkgs.get(r[5])
        groups.setdefault(key, []).append(r)
    root_items = []
    for key in sorted(groups, key=lambda k: (k is None, k or 0)):
        rs = groups[key]
        ok = sum(1 for r in rs if r[2] == "ok")
        if key is None:
            title = Text("no PR yet", style="bold")
        else:
            p = titles.get(key, {})
            title = Text(f"#{key}", style="bold")
            title.stylize(f"link https://github.com/{FORK}/pull/{key}")
            title.append(" draft" if p.get("isDraft") else " ready", style="dim" if p.get("isDraft") else "bold")
            title.append(f"  {p.get('headRefName', '')[8:]}", style="dim")
        title.append(f"  {ok}/{len(rs)}", style="dim")
        cells = []
        for name, ver, kind, e, logp, _ in sorted(rs, key=lambda r: (r[1][:1] in "^%" and r[1] != "", r[0])):
            ic, stl = ICON[kind]
            label = link(f"{name} {ver}", logp if kind == "fail" else None,
                         "underline" if kind == "fail" and logp else ("dim" if kind in ("queued", "new") else ""))
            cells.append(Text.assemble((ic + " ", stl), label))
        root_items.append(Group(title, Columns(cells, padding=(0, 2), equal=True), Text("")))
    roots_panel = Panel(Group(*root_items) if root_items else Text("no roots", style="dim"),
                        title="bumped packages by fork PR", border_style="dim", box=box.ROUNDED)

    # ---- agents
    at = Table.grid(padding=(0, 1))
    if pending:
        for br, subj in pending.items():
            at.add_row(Text(br, style="bold"), Text(f"{len(subj)} not integrated", style="dim"))
            for s in subj[:4]:
                at.add_row("", Text(s[:70], style="dim"))
    else:
        at.add_row(Text("all agent commits integrated", style="dim"))
    agent_panel = Panel(at, title="agents", border_style="dim", box=box.ROUNDED)

    lay = Layout()
    lay.split_column(
        Layout(head, size=1),
        Layout(name="top", size=8),
        Layout(name="mid", size=max(6, min(14, len(active) + 2, 14))),
        Layout(roots_panel, name="roots"),
        Layout(agent_panel, size=min(10, 2 + sum(1 + min(4, len(v)) for v in pending.values()) or 3)),
    )
    lay["top"].split_row(Layout(sys_panel), Layout(prog_panel))
    lay["mid"].split_row(
        Layout(Panel(bt, title="building now", border_style="dim", box=box.ROUNDED), ratio=3),
        Layout(Panel(ev, title="recent", border_style="dim", box=box.ROUNDED), ratio=2),
    )

    # OSC 9;4: 1 = normal, 2 = error, 4 = paused/warning, 0 = clear
    if not up or not total:
        osc = (0, 0)
    elif kfail or stalled_for > 180:
        osc = (2, int(100 * frac))
    elif held:
        osc = (4, int(100 * frac))
    else:
        osc = (1, int(100 * frac))
    return lay, osc


def osc94(console, state, pct):
    seq = f"\x1b]9;4;{state};{pct}\x07"
    if os.environ.get("TMUX"):
        seq = "\x1bPtmux;" + seq.replace("\x1b", "\x1b\x1b") + "\x1b\\"
    console.file.write(seq)
    console.file.flush()


def main():
    console = Console(color_system="standard")
    state, slow = State(), Slow()
    if "--once" in sys.argv:
        slow.refresh()
        lay, _ = render(state, slow, console)
        console.print(lay, height=console.height)
        return
    last_osc = None
    try:
        with Live(console=console, screen=True, auto_refresh=False) as live:
            while True:
                lay, osc = render(state, slow, console)
                live.update(lay, refresh=True)
                if osc != last_osc:
                    osc94(console, *osc)
                    last_osc = osc
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        osc94(console, 0, 0)


if __name__ == "__main__":
    main()
