# syntax=docker/dockerfile:1.7

# Build rcon-cli for the final image architecture without emulating the target.
FROM --platform=$BUILDPLATFORM golang:1.23.1-alpine AS rcon-cli-builder

ARG TARGETOS
ARG TARGETARCH
ARG RCON_VERSION="0.10.3"
ARG RCON_SOURCE_SHA256="e871753e970300ff4fade6bc7e39eb086fd7a87c772657870b071b9e5f0468fe"

WORKDIR /build
SHELL ["/bin/ash", "-o", "pipefail", "-c"]

RUN wget -q \
      "https://github.com/gorcon/rcon-cli/archive/refs/tags/v${RCON_VERSION}.tar.gz" \
      -O /tmp/rcon.tar.gz \
    && echo "${RCON_SOURCE_SHA256}  /tmp/rcon.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/rcon.tar.gz --strip-components=1 -C /build \
    && CGO_ENABLED=0 GOOS="${TARGETOS}" GOARCH="${TARGETARCH}" \
      go build -trimpath -ldflags="-s -w" -o /build/rcon-cli ./cmd/gorcon

# Select and verify the self-contained DepotDownloader package for the final
# image architecture. This stage runs on the build platform because extracting
# an archive does not require target emulation.
FROM --platform=$BUILDPLATFORM debian:bookworm-slim AS depotdownloader

ARG TARGETARCH
ARG DEPOT_DOWNLOADER_VERSION="3.4.0"
ARG DEPOT_DOWNLOADER_SHA256_AMD64="a999dec66b4850fc961bd50366696d23c2d0fad7b18790e6a5647b2f19097a53"
ARG DEPOT_DOWNLOADER_SHA256_ARM64="d9fb612ccebc1db8eeea3b4045d2221ec70431381393ce908fb72f01d4f9c812"

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl file unzip \
    && case "${TARGETARCH}" in \
      amd64) archive_arch="x64"; archive_sha256="${DEPOT_DOWNLOADER_SHA256_AMD64}"; file_arch="x86-64" ;; \
      arm64) archive_arch="arm64"; archive_sha256="${DEPOT_DOWNLOADER_SHA256_ARM64}"; file_arch="ARM aarch64" ;; \
      *) echo "Unsupported target architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
    && curl -fL --retry 3 \
      "https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_${DEPOT_DOWNLOADER_VERSION}/DepotDownloader-linux-${archive_arch}.zip" \
      -o /tmp/depotdownloader.zip \
    && echo "${archive_sha256}  /tmp/depotdownloader.zip" | sha256sum -c - \
    && mkdir -p /out/depotdownloader \
    && unzip -q /tmp/depotdownloader.zip -d /out/depotdownloader \
    && chmod 0755 /out/depotdownloader/DepotDownloader \
    && file /out/depotdownloader/DepotDownloader | grep -Fq "${file_arch}"

# linux/arm64 only. The container userspace is native ARM64, and FEX runs
# nothing but the game's bundled x86-64 JVM.
#
# Ubuntu is the base because FEX publishes ARM64 packages for it. The digest
# is the one the README's measurements were taken on.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09

ARG TARGETARCH
ARG TARGETPLATFORM

# The FEX package source keeps only its newest release and deletes each older
# one about a day after it is replaced, so an exact version cannot stay
# installable. Empty installs the newest. A value such as 2612.1-1~n makes the
# build fail once that version is gone, which is the signal to test again.
ARG FEX_PACKAGE_VERSION=""
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      erofs-utils \
      file \
      gettext-base \
      gpg-agent \
      jq \
      libicu74 \
      procps \
      software-properties-common \
      squashfs-tools \
      util-linux \
    && add-apt-repository -y ppa:fex-emu/fex \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      "fex-emu-armv8.2${FEX_PACKAGE_VERSION:+=${FEX_PACKAGE_VERSION}}" \
    && dpkg-query -W -f='Installed ${Package} ${Version}\n' fex-emu-armv8.2 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# FEX needs an x86-64 root filesystem for the libraries the JVM links against.
# The downloaded archive is deleted after extraction to keep the image small.
RUN FEXRootFSFetcher -y -x --force-ui=tty --distro-name ubuntu --distro-version 24.04 \
    && find /root/.local/share/fex-emu/RootFS -maxdepth 1 -type f -delete \
    && test -d /root/.local/share/fex-emu/RootFS/Ubuntu_24_04

RUN useradd -m -s /bin/bash steam

COPY --from=rcon-cli-builder /build/rcon-cli /usr/bin/rcon-cli
COPY --from=depotdownloader /out/depotdownloader /depotdownloader

ENV HOME=/home/steam \
    CONFIG_DIR=/project-zomboid-config \
    ADMIN_USERNAME=admin \
    ADMIN_PASSWORD=admin \
    DEFAULT_PORT=16261 \
    UDP_PORT=16262 \
    RCON_PORT=27015 \
    MAX_PLAYERS=32 \
    SERVER_NAME=pzserver \
    STEAM_VAC=true \
    USE_STEAM=true \
    SERVER_BRANCH="" \
    MEMORY_XMX_GB=8 \
    MEMORY_XMS_GB="" \
    VM_ARGS="" \
    ARM64_JVM_PROFILE=compatibility \
    ARM64_VM_ARGS="" \
    FEX_ROOTFS=/root/.local/share/fex-emu/RootFS/Ubuntu_24_04 \
    IMAGE_ARCH=${TARGETARCH} \
    IMAGE_PLATFORM=${TARGETPLATFORM}

COPY ./scripts /home/steam/server/
COPY ./fex/start-fex.sh /home/steam/server/start-fex.sh
COPY branding /branding

# start.sh hands ARM64 over to the Box64 launcher. This image has no Box64, so
# that one line is pointed at the FEX launcher and the build fails if the line
# was not found.
RUN mkdir -p /project-zomboid /project-zomboid-config \
    && sed -i "s#exec /home/steam/server/start-box64.sh#exec /home/steam/server/start-fex.sh#" /home/steam/server/start.sh \
    && grep -q "start-fex.sh" /home/steam/server/start.sh \
    && chmod 0755 /home/steam/server/*.sh

WORKDIR /home/steam/server

HEALTHCHECK --interval=30s --timeout=10s --start-period=40m --retries=5 \
    CMD ["/home/steam/server/healthcheck.sh"]

ENTRYPOINT ["/home/steam/server/init.sh"]
