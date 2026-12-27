# zomboid-server-arm64

A Project Zomboid dedicated server in Docker for ARM64 hosts, such as Ampere cloud instances.

The game ships for x86-64 only. This image keeps the container native ARM64 and uses [FEX-Emu](https://fex-emu.com) to run one thing, the JVM bundled with the game. It also carries JVM settings that remove multi-second freezes found under emulation, with the measurements behind each one.

It is modified from other people's work. See [Credits](#credits).

## Requirements

| | |
|---|---|
| Host | `linux/arm64` with Docker and Docker Compose |
| CPU | ARMv8.2 or newer, because the image installs FEX's `fex-emu-armv8.2` package |
| Memory | Enough for the JVM heap, which is 10 GB in `.env.example` |
| Network | UDP ports 16261 and 16262 reachable by players |

## Quick start

```bash
git clone https://github.com/ohgree/zomboid-server-arm64.git
cd zomboid-server-arm64
cp .env.example .env
```

Edit `.env` before the first start. Change `RCON_PASSWORD` and `ADMIN_PASSWORD`, because the server refuses to start with the placeholders. Set `PUID` and `PGID` to the user that should own the server's files.

```bash
docker compose up -d --build
docker compose logs -f
```

To skip the build, pull the prebuilt image under the name that `docker-compose.yml` uses and start without `--build`.

```bash
docker pull ghcr.io/ohgree/zomboid-server-arm64:latest
docker tag ghcr.io/ohgree/zomboid-server-arm64:latest pz-server-fex:local
docker compose up -d
```

Each image is also tagged with the FEX version it contains, such as `fex-2612.1`, and each release with its version, such as `1.0.0`.

The first start downloads the game into `server-files`. The server is ready when the log prints `SERVER STARTED`.

The server console is reached from inside the container, so the RCON port is never published.

```bash
docker exec projectzomboid rcon-cli -c /home/steam/server/rcon.yml players
```

`docker compose stop` saves the world before the server exits.

## Settings

All settings live in `.env`.

| Variable | In `.env.example` | Purpose |
|---|---|---|
| `PUID`, `PGID` | `1000` | User and group that own `server-files` and `server-data`. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `admin`, `CHANGEME` | The server's admin account. |
| `RCON_PASSWORD` | `CHANGEME` | Password for the server console. |
| `RCON_PORT` | `27015` | Console port inside the container. |
| `SERVER_NAME` | `pzserver` | Names the world and its config files. |
| `DEFAULT_PORT`, `UDP_PORT` | `16261`, `16262` | Game ports. Change the port mapping in `docker-compose.yml` to match. |
| `MAX_PLAYERS` | `32` | Player limit. |
| `MEMORY_XMX_GB`, `MEMORY_XMS_GB` | `10`, `10` | Maximum and initial JVM heap in GB. |
| `ARM64_JVM_PROFILE` | `compatibility` | A preset of JVM options. |
| `ARM64_VM_ARGS` | See [JVM settings](#jvm-settings) | Extra JVM options, separated by commas. |
| `VM_ARGS` | empty | More JVM options, separated by commas. |
| `UPDATE_ON_START` | `true` | Updates the game from Steam on every start. `false` skips the update when the game is already installed. |
| `SERVER_BRANCH` | empty | Steam branch, such as `unstable`. Empty selects the public branch. |
| `STEAM_VAC` | `true` | Passed to the game server. |
| `USE_STEAM` | `true` | `false` starts the server with `-nosteam`. |

Heap sizes go in the memory variables. The image rejects `-Xmx` and `-Xms` in `VM_ARGS` and `ARM64_VM_ARGS`.

The image writes these options into the game's `ProjectZomboid64.json` on every start, so they survive game updates.

| Profile | JVM options |
|---|---|
| `compatibility` | Serial collector, compressed pointers off, tiered compilation off |
| `default` | G1 collector with tiered compilation on |
| `interpreter` | Serial collector, compressed pointers off, no JIT compiler. Very slow, for diagnosis only. |
| `none` | Nothing. Every option then comes from `VM_ARGS` and `ARM64_VM_ARGS`. |

A collector named in `ARM64_VM_ARGS` replaces the profile's collector and leaves the rest of the profile in place.

## Files

| Path | Content |
|---|---|
| `server-files/` | The game and its Workshop mods, downloaded on start |
| `server-data/Server/<SERVER_NAME>.ini` | Server options, including the mod list and the join password |
| `server-data/Server/<SERVER_NAME>_SandboxVars.lua` | Sandbox settings |
| `server-data/Saves/Multiplayer/<SERVER_NAME>/` | The world |
| `server-data/gc.log` | The JVM's collection log, replaced on each start |

Edit the config files while the server is stopped.

## JVM settings

`.env.example` sets these in `ARM64_VM_ARGS`.

| Setting | Why |
|---|---|
| `-XX:+UseParallelGC` | The `compatibility` profile selects the Serial collector, which cleans the whole heap on one thread. Parallel does the same work on every core. |
| `-XX:ReservedCodeCacheSize=512m` | The profile turns tiered compilation off, and Java then reserves only 48 MB for compiled code. Each time the server crosses that store's threshold, Java runs a full collection. |
| `-XX:MetaspaceSize=512m` | Stops the full collections that the class-metadata threshold otherwise triggers during startup. |
| `-Xlog:gc:file=/project-zomboid-config/gc.log` | Records every collection with its cause and pause length. |

The server stops completely during a collection, so players see each pause as a freeze. These are the pauses during drives of about eight minutes.

| Settings | Full collections | Longest pause |
|---|---:|---:|
| Serial with the 48 MB code store, the profile's defaults | 4 in two drives | 5.5 s |
| Parallel with the 48 MB code store | 1 in one drive | 2.7 s |
| Parallel with the settings above | 0 in two drives | 0.36 s |

The Serial figures are the collector thread's CPU time read from thread dumps, because collection logging was off for those runs. The other two rows come from `gc.log`, where both full collections name `CodeCache GC Threshold` as their cause.

## Measurements

Every number in this document comes from one machine.

| | |
|---|---|
| Host | Oracle Cloud Ampere A1, Neoverse-N1, 4 cores, 24 GB |
| Host OS | Ubuntu 24.04, kernel 6.17 |
| Game | Project Zomboid 42.23 with 151 Workshop items |
| Java | The JVM bundled with the game, Azul Zulu 25.0.5 |
| FEX | 2612.1 |

### FEX against Box64

The ARM64 image this one is based on runs the game through Box64. Boot time runs from container start to `SERVER STARTED` on an existing world.

| Emulator | Boot time | Result |
|---|---:|---|
| Box64 0.4.3, the version that image pins | not comparable | 4 of 10 boots crashed or hung |
| Box64 0.4.5 | 285 to 294 s | 14 of 14 clean |
| FEX 2612.1 | 175 to 196 s | 21 of 21 clean |

In play the difference was larger than the boot times suggest. With one player driving through new terrain, chunk loading stalled for up to a minute on Box64 and for under a second on FEX. That is a player's observation, not a measurement.

### Tested and rejected

| Change | Result |
|---|---|
| FEX with TSO emulation off | 9 percent faster boot. It removes the x86 memory-ordering guarantee that a multi-threaded JVM relies on, so it is not safe for a save. |
| FEX with multiblock off | 48 percent slower boot. |
| `ARM64_JVM_PROFILE=default` | Slower boot, and 1 of 5 boots crashed. |
| G1 collector | 196 s boot against 177 s for Parallel. |
| Larger FEX lookup caches | No measurable change in play. |

### Warm-up after a restart

Compiled code is not kept between runs. For the first minutes of play after every start, the JIT compiler uses 25 to 50 percent of a core and chunk loading is slower. The only remedy is to restart less often.

## What is pinned

| Input | State |
|---|---|
| Ubuntu base image | Pinned by digest in `Dockerfile`. |
| rcon-cli and DepotDownloader | Pinned by version and checksum. |
| FEX | Not pinned. Its package source deletes each release about a day after the next one is published, so the build installs the newest. The build log prints the installed version, and the `FEX_PACKAGE_VERSION` build argument forces an exact one while it exists. |
| FEX root filesystem | Not pinned. `FEXRootFSFetcher` downloads the current Ubuntu 24.04 image. |
| Game and mods | Not pinned. The server downloads the current versions when it starts. |

## Tools

| File | Purpose |
|---|---|
| `tools/mod_update_check.py` | Restarts the server when a Workshop mod it uses is behind Steam's version and nobody is online. `tools/systemd` holds an example unit and timer. |
| `tools/thread_sampler.sh` | Makes the JVM print thread dumps to the container log while players are online. |
| `tools/thread_cpu.py` | Turns those dumps into CPU use per thread, which shows whether time goes to the main loop, chunk loading, the JIT compiler or the collector. |

## Troubleshooting

The container reports `starting` until the server answers on its console, and the health check allows 40 minutes for a first start.

```bash
docker inspect projectzomboid --format '{{json .State.Health}}'
docker compose logs --tail 100
```

A JVM crash leaves an `hs_err_pid*.log` file in `server-files`. That file contains the server's full command line, which includes the admin password, so remove the password before sharing it.

Long freezes show up in `server-data/gc.log` as `Pause Full` lines. The text in parentheses names what triggered each one.

## Bundled software

The image contains these components. The game itself is not in the image, because the server downloads it from Steam on first start.

| Component | License | Source |
|---|---|---|
| The scripts in this repository | GPL-3.0 | This repository |
| [FEX-Emu](https://github.com/FEX-Emu/FEX) | MIT | Its Ubuntu package, whose copyright file is at `/usr/share/doc/fex-emu-armv8.2/copyright` |
| [rcon-cli](https://github.com/gorcon/rcon-cli) 0.10.3 | MIT | Built from its source archive |
| [DepotDownloader](https://github.com/SteamRE/DepotDownloader) 3.4.0 | GPL-2.0 | Its release archive, with the license at `/depotdownloader/LICENSE` |
| Ubuntu 24.04 ARM64 packages | Per package | Each package's copyright file is under `/usr/share/doc` |
| Ubuntu 24.04 x86-64 root filesystem for FEX | Per package | Each package's copyright file is under `/root/.local/share/fex-emu/RootFS/Ubuntu_24_04/usr/share/doc` |

## Credits

The container scripts come from [indifferentbroccoli/projectzomboid-server-docker](https://github.com/indifferentbroccoli/projectzomboid-server-docker). The ARM64 launch path, the JVM profiles and the health check come from [vikychoi's ARM64 work](https://github.com/indifferentbroccoli/projectzomboid-server-docker/pull/58) on that project. This repository was modified from that work in December 2026. It replaces Box64 with FEX-Emu, removes the x86-64 and Box64 paths, and adds the JVM settings, the tools and the measurements.

Licensed under GPL-3.0. See `LICENSE`.
