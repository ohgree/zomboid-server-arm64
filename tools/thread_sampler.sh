#!/usr/bin/env bash
# Samples what every Java thread in the server is doing while players are
# online. Sending QUIT to a JVM makes it print a dump of all threads, each
# with the CPU time it has used so far, into the container log. The server
# keeps running. tools/thread_cpu.py turns two or more dumps into CPU use per
# thread.
#
# Usage: tools/thread_sampler.sh [seconds, default 3600]
# Set DOCKER="sudo -n docker" when the user is not in the docker group.
set -u

DOCKER=${DOCKER:-docker}
CONTAINER=${PZ_CONTAINER:-projectzomboid}
END=$(( $(date +%s) + ${1:-3600} ))
online=0
checked=0

while [ "$(date +%s)" -lt "$END" ]; do
    now=$(date +%s)

    if [ $(( now - checked )) -ge 20 ]; then
        if $DOCKER exec "$CONTAINER" rcon-cli -c /home/steam/server/rcon.yml players 2>/dev/null \
            | grep -q "Players connected (0)"; then
            online=0
        else
            online=1
        fi
        checked=$now
    fi

    if [ "$online" = 1 ]; then
        # Under FEX the JVM's process name is not "java", so it is found by
        # the path in its arguments.
        pid=$($DOCKER exec "$CONTAINER" sh -c "ps -eo pid,args | grep '[j]re64/bin/java' | awk '{print \$1}' | head -1")
        [ -n "$pid" ] && $DOCKER exec "$CONTAINER" sh -c "kill -QUIT $pid"
    fi

    sleep 3
done
