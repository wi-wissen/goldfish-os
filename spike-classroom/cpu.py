#!/usr/bin/python3
# Classroom spike: CPU use over SECONDS, per process of interest and for the
# whole VM, in percent of one CPU core (100 = one core busy).
#   cpu.py SECONDS LABEL
import json
import os
import sys
import time

INTEREST = ("gnome-shell", "pipewire", "wireplumber", "agent.py", "Xwayland", "doc.py")
HZ = os.sysconf("SC_CLK_TCK")


def procs():
    out = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
            stat = open(f"/proc/{pid}/stat").read()
        except OSError:
            continue
        name = stat[stat.index("(") + 1:stat.rindex(")")]
        key = next((k for k in INTEREST if k in cmd or k == name), None)
        if key:
            f = stat[stat.rindex(")") + 2:].split()
            out[pid] = (key, int(f[11]) + int(f[12]))
    return out


def total():
    f = [int(x) for x in open("/proc/stat").readline().split()[1:]]
    return sum(f), f[3] + f[4]


secs = float(sys.argv[1])
label = sys.argv[2]
p0, (t0, i0) = procs(), total()
time.sleep(secs)
p1, (t1, i1) = procs(), total()
res = {}
for pid, (key, ticks) in p1.items():
    if pid in p0:
        res[key] = res.get(key, 0) + (ticks - p0[pid][1]) / HZ / secs * 100
ncpu = os.cpu_count()
res = {k: round(v, 1) for k, v in sorted(res.items())}
res["vm_total_percent_of_all_cpus"] = round((1 - (i1 - i0) / (t1 - t0)) * 100, 1)
res["cpus"] = ncpu
print(json.dumps({"label": label, "seconds": secs, "cpu_percent_of_one_core": res}))
