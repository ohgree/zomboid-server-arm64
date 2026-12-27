"""
Restart the server when a Workshop mod it uses has a newer version on Steam.

Players cannot join while the server holds an older copy of a mod than Steam
serves, and the server only downloads mods when it starts. This compares the
installed versions with Steam's and restarts the container when one is behind.
It never restarts while a player is online.

Run it from a timer. tools/systemd holds an example unit and timer.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("PZ_SERVER_ROOT") or Path(__file__).resolve().parent.parent)
ACF = ROOT / "server-files/steamapps/workshop/appworkshop_108600.acf"
INI = ROOT / "server-data/Server" / (os.environ.get("SERVER_NAME", "pzserver") + ".ini")
STATE = ROOT / "mod-update-check.state.json"
CONTAINER = os.environ.get("PZ_CONTAINER", "projectzomboid")
COMPOSE_FILE = os.environ.get("PZ_COMPOSE_FILE")
API = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"

# A mod whose download keeps failing would otherwise restart the server on
# every run.
RETRY_SAME_UPDATE_AFTER_SECONDS = 6 * 3600


def log(message):
    print(message, flush=True)


def run(args, timeout):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def container_running():
    result = run(["docker", "inspect", "-f", "{{.State.Status}}", CONTAINER], 20)
    return result.returncode == 0 and result.stdout.strip() == "running"


def wanted_items():
    for line in INI.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("WorkshopItems="):
            return [item for item in line.split("=", 1)[1].strip().split(";") if item.isdigit()]
    return []


def installed_versions():
    text = ACF.read_text(encoding="utf-8", errors="replace")
    block = text.split('"WorkshopItemsInstalled"', 1)[1].split('"WorkshopItemDetails"', 1)[0]
    pattern = re.compile(r'"(\d+)"\s*\{[^}]*?"timeupdated"\s*"(\d+)"', re.S)
    return {match.group(1): int(match.group(2)) for match in pattern.finditer(block)}


def workshop_versions(items):
    fields = [("itemcount", str(len(items)))]
    fields += [(f"publishedfileids[{index}]", item) for index, item in enumerate(items)]
    request = urllib.request.Request(API, urllib.parse.urlencode(fields).encode())
    with urllib.request.urlopen(request, timeout=30) as response:
        details = json.load(response)["response"]["publishedfiledetails"]
    return {d["publishedfileid"]: int(d["time_updated"]) for d in details if d.get("result") == 1}


def players_online():
    result = run(["docker", "exec", CONTAINER, "rcon-cli", "-c", "/home/steam/server/rcon.yml", "players"], 30)
    match = re.search(r"Players connected \((\d+)\)", result.stdout)
    return int(match.group(1)) if match else None


def main():
    if not container_running():
        log("server is not running, nothing to check")
        return 0

    items = wanted_items()
    installed = installed_versions()
    current = workshop_versions(items)
    outdated = {
        item: current[item]
        for item in items
        if item in current and current[item] > installed.get(item, 0)
    }

    if not outdated:
        log(f"all {len(items)} workshop items are current")
        return 0

    log(f"outdated items: {', '.join(sorted(outdated))}")

    players = players_online()
    if players is None:
        log("server console did not answer, skipping this run")
        return 0
    if players > 0:
        log(f"{players} players online, not restarting")
        return 0

    previous = json.loads(STATE.read_text()) if STATE.exists() else {}
    same_update = previous.get("outdated") == outdated
    recent = time.time() - previous.get("restarted_at", 0) < RETRY_SAME_UPDATE_AFTER_SECONDS
    if same_update and recent:
        log("already restarted for this update recently, skipping")
        return 0

    STATE.write_text(json.dumps({"outdated": outdated, "restarted_at": time.time()}))
    compose = ["docker", "compose", "--project-directory", str(ROOT)]
    if COMPOSE_FILE:
        compose += ["-f", str(ROOT / COMPOSE_FILE)]
    stopped = run(compose + ["stop"], 300)
    started = run(compose + ["up", "-d"], 300)
    log(f"stop exit code {stopped.returncode}, start exit code {started.returncode}")
    return started.returncode


if __name__ == "__main__":
    sys.exit(main())
