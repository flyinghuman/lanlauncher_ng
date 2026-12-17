# Linux test client for the LLNG test lab (LLNG-362). BASE selects the distribution;
# the bundled programs of older versions under test need glibc 2.39 or newer (Debian 13, Ubuntu 24.04).
ARG BASE=debian:trixie-slim
FROM ${BASE}

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends \
        ca-certificates curl dnsmasq-base fuse3 iproute2 procps python3 python3-venv socat strace tini util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash player \
    && install -d -o player -g player /media/library

COPY entrypoint.sh /usr/local/bin/llng-lab-entrypoint
RUN chmod 0755 /usr/local/bin/llng-lab-entrypoint

EXPOSE 18090
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/llng-lab-entrypoint"]
