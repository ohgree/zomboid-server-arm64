"""
Report CPU use per Java thread from the thread dumps in a server log.

Each line of a HotSpot thread dump carries the CPU time that thread has used
since it started. The difference between two dumps is therefore exact CPU use
for the time between them, with no profiler attached to the server.

Usage:
    docker logs -t projectzomboid > server.log 2>&1
    python3 tools/thread_cpu.py server.log 12:58:30 13:09:30

The two times are UTC, as docker logs -t prints them. tools/thread_sampler.sh
produces the dumps.
"""

import collections
import re
import sys

LINE = re.compile(r"^\d{4}-\d\d-\d\dT(\d\d):(\d\d):(\d\d)\.(\d+)Z (.*)$")
THREAD = re.compile(r'^"([^"]+)".*? cpu=([\d.]+)ms elapsed=')
WINDOW_SECONDS = 30


def seconds(text):
    hours, minutes, secs = (int(part) for part in text.split(":"))
    return hours * 3600 + minutes * 60 + secs


def clock(value):
    value = int(value)
    return "%02d:%02d:%02d" % (value // 3600, value % 3600 // 60, value % 60)


def group(name):
    return re.sub(r"[-#]?\d+$", "", name).strip()


def read_dumps(path):
    dumps = []
    current = None
    with open(path, errors="replace") as log:
        for raw in log:
            match = LINE.match(raw.rstrip("\n"))
            if not match:
                continue
            hours, minutes, secs, fraction, body = match.groups()
            when = int(hours) * 3600 + int(minutes) * 60 + int(secs) + float("0." + fraction)
            if body.startswith("Full thread dump"):
                current = {"time": when, "cpu": {}}
                dumps.append(current)
                continue
            if current is None:
                continue
            thread = THREAD.match(body)
            if thread:
                current["cpu"][thread[1]] = float(thread[2])
    return dumps


def used_between(earlier, later):
    used = collections.Counter()
    for name, cpu in later["cpu"].items():
        if name in earlier["cpu"]:
            used[group(name)] += max(0.0, cpu - earlier["cpu"][name])
    return used


def percent(milliseconds, span):
    return milliseconds / 10 / span


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)

    path, start, end = sys.argv[1], seconds(sys.argv[2]), seconds(sys.argv[3])
    dumps = [dump for dump in read_dumps(path) if start <= dump["time"] <= end]
    if len(dumps) < 2:
        sys.exit("fewer than two thread dumps between those times")

    pairs = list(zip(dumps, dumps[1:]))
    span = dumps[-1]["time"] - dumps[0]["time"]
    total = collections.Counter()
    for earlier, later in pairs:
        total += used_between(earlier, later)

    print("%s to %s, %d dumps over %.0f s" % (clock(dumps[0]["time"]), clock(dumps[-1]["time"]), len(dumps), span))
    print("CPU use per thread group, as a percent of one core:")
    for name, used in total.most_common(12):
        print("  %5.1f%%  %s" % (percent(used, span), name))
    print("  %5.1f%%  all Java threads" % percent(sum(total.values()), span))

    columns = [name for name, _ in total.most_common(6)]
    print("per %d s: %s" % (WINDOW_SECONDS, " | ".join(name[:14] for name in columns)))
    window_start = dumps[0]
    window = collections.Counter()
    for earlier, later in pairs:
        window += used_between(earlier, later)
        length = later["time"] - window_start["time"]
        if length >= WINDOW_SECONDS or later is dumps[-1]:
            cells = ("%5.0f%%" % percent(window[name], length) + " " * max(0, len(name[:14]) - 6) for name in columns)
            print("  %s  %s" % (clock(window_start["time"]), " | ".join(cells)))
            window_start = later
            window = collections.Counter()

    # A gap far longer than the sampling interval means the JVM could not
    # answer, which is what a long collection pause looks like.
    gaps = sorted(((later["time"] - earlier["time"], earlier["time"]) for earlier, later in pairs), reverse=True)[:6]
    print("longest gaps between dumps: " + ", ".join("%.1f s at %s" % (gap, clock(when)) for gap, when in gaps))

    saturated = 0
    for earlier, later in pairs:
        used = later["cpu"].get("main", 0) - earlier["cpu"].get("main", 0)
        if percent(used, later["time"] - earlier["time"]) > 90:
            saturated += 1
    print("main thread above 90%% of a core in %d of %d intervals" % (saturated, len(pairs)))


if __name__ == "__main__":
    main()
