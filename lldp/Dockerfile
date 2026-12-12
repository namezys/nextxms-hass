FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends lldpd python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/local/libexec/lldp
COPY start.sh configure_lldp.py ./

ENTRYPOINT ["/bin/bash", "/usr/local/libexec/lldp/start.sh"]
