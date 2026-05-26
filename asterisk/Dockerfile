FROM andrius/asterisk:20

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    curl \
    asterisk-core-sounds-en \
    asterisk-core-sounds-en-gsm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/stasis
COPY scripts/stasis_app.py /opt/stasis/stasis_app.py
COPY scripts/requirements.txt /opt/stasis/requirements.txt
RUN python3 -m venv /opt/stasis/venv \
    && /opt/stasis/venv/bin/pip install --no-cache-dir -r /opt/stasis/requirements.txt

COPY etc/asterisk/ /etc/asterisk/
COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 5060/udp 5060/tcp 8088 8089 10000-10100/udp

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD asterisk -rx "core show version" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
