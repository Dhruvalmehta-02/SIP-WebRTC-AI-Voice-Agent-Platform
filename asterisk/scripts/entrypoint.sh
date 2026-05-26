#!/bin/bash
set -e

EXTERNAL_IP="${ASTERISK_EXTERNAL_IP:-127.0.0.1}"
echo "Using ASTERISK_EXTERNAL_IP=${EXTERNAL_IP} for SDP/NAT"
# Strip Windows CRLF so sed works on bind-mounted configs from the host
sed -i 's/\r$//' /etc/asterisk/rtp.conf /etc/asterisk/pjsip.conf
sed -i "s/__EXTERNAL_IP__/${EXTERNAL_IP}/g" /etc/asterisk/rtp.conf /etc/asterisk/pjsip.conf
sed -i "s/^externaddr=.*/externaddr=${EXTERNAL_IP}/" /etc/asterisk/rtp.conf
sed -i "s/^externhost=.*/externhost=${EXTERNAL_IP}/" /etc/asterisk/rtp.conf
sed -i "s/^external_media_address=.*/external_media_address=${EXTERNAL_IP}/" /etc/asterisk/pjsip.conf
sed -i "s/^external_signaling_address=.*/external_signaling_address=${EXTERNAL_IP}/" /etc/asterisk/pjsip.conf

# Substitute ARI password from env if provided
if [ -n "${ASTERISK_ARI_PASSWORD:-}" ]; then
    sed -i "s/changeme/${ASTERISK_ARI_PASSWORD}/g" /etc/asterisk/ari.conf
fi

# Start Asterisk in foreground
asterisk -f -U asterisk -G asterisk &

# Wait for Asterisk to be ready
for i in $(seq 1 30); do
    if asterisk -rx "core show version" > /dev/null 2>&1; then
        break
    fi
    sleep 1
done

# Start Stasis ARI application
exec /opt/stasis/venv/bin/python /opt/stasis/stasis_app.py
