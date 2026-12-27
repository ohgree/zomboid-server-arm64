#!/bin/bash

set -Eeuo pipefail

source "/home/steam/server/functions.sh"

if [ "$(container_arch)" != arm64 ]; then
    LogError "The FEX launcher is only valid in the linux/arm64 image"
    exit 1
fi

if ! fex_bin="$(command -v FEX)"; then
    LogError "FEX executable not found"
    exit 1
fi

if [ ! -d "${FEX_ROOTFS:-}" ]; then
    LogError "FEX_ROOTFS does not point at a directory: ${FEX_ROOTFS:-}"
    exit 1
fi

server_dir="${PZ_SERVER_DIR:-/project-zomboid}"
json_file="${server_dir}/ProjectZomboid64.json"

if [ ! -f "$json_file" ]; then
    LogError "Launcher metadata not found: $json_file"
    exit 1
fi

if ! jq -e '
    (.mainClass | type == "string" and length > 0) and
    (.classpath | type == "array" and length > 0 and all(.[]; type == "string" and length > 0)) and
    (.vmArgs | type == "array" and all(.[]; type == "string"))
' "$json_file" >/dev/null; then
    LogError "Invalid Project Zomboid launcher metadata in $json_file"
    exit 1
fi

java_bin="${server_dir}/jre64/bin/java"
if [ ! -x "$java_bin" ]; then
    LogError "Downloaded x86-64 Java executable was not found at $java_bin"
    exit 1
fi

java_description="$(file -b "$java_bin")"
if [[ "$java_description" != *x86-64* ]] && [[ "$java_description" != *x86_64* ]]; then
    LogError "Expected an x86-64 bundled JVM, got: $java_description"
    exit 1
fi

main_class="$(jq -r '.mainClass' "$json_file")"
main_class="${main_class//\//.}"

mapfile -d '' -t classpath_entries < <(jq -j '.classpath[] | ., "\u0000"' "$json_file")
mapfile -d '' -t vm_args < <(jq -j '.vmArgs[] | ., "\u0000"' "$json_file")

classpath="$(IFS=:; printf '%s' "${classpath_entries[*]}")"
jre_dir="${server_dir}/jre64"

guest_library_dirs=(
    "${server_dir}/linux64"
    "${server_dir}/natives"
    "${server_dir}"
    "${jre_dir}/lib"
    "${jre_dir}/lib/server"
)

existing_library_dirs=()
for library_dir in "${guest_library_dirs[@]}"; do
    if [ -d "$library_dir" ]; then
        existing_library_dirs+=("$library_dir")
    fi
done

LD_LIBRARY_PATH="$(IFS=:; printf '%s' "${existing_library_dirs[*]}")"
export LD_LIBRARY_PATH

if [ -f "${jre_dir}/lib/libjsig.so" ]; then
    export LD_PRELOAD="${jre_dir}/lib/libjsig.so"
fi

if [ "${1:-}" = "--validate-only" ]; then
    LogSuccess "ARM64 launcher metadata validated (JVM: $java_bin, main class: $main_class)"
    exit 0
fi

cd "$server_dir"

LogInfo "Launching the downloaded x86-64 JVM through FEX"
exec "$fex_bin" "$java_bin" "${vm_args[@]}" -cp "$classpath" "$main_class" "$@"
