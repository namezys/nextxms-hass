FROM ghcr.io/netxms/agent:7.0.6@sha256:ee2617c7fa209b11fe5bfbf02c1df0fc2b43bbdd3b035842f5133c0a585c431e

RUN apt-get update \
    && apt-get install -y --no-install-recommends smartmontools lm-sensors jq python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/local/libexec/netxms
COPY start.sh configure_agent.py collect-sensors.sh sensors.jq data-volume.awk ./
COPY base.conf /etc/netxms-haos/base.conf
COPY profiles/*.jq ./profiles/

ENTRYPOINT ["/bin/bash", "/usr/local/libexec/netxms/start.sh"]
