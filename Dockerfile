FROM --platform=$BUILDPLATFORM alpine:3.25 AS transmission-uis

# These are static assets. Build once on the host architecture, even for ARM.
RUN apk upgrade --no-cache && apk add --no-cache curl ca-certificates unzip
WORKDIR /opt/transmission-ui
RUN set -eu; \
    fetch() { curl --fail --silent --show-error --location --retry 3 --proto '=https' -o "${2:-/tmp/ui.tar.gz}" "$1"; }; \
    fetch https://github.com/killemov/Shift/archive/master.tar.gz; \
    mkdir shift; tar -xzf /tmp/ui.tar.gz --strip-components=1 -C shift; \
    fetch https://github.com/johman10/flood-for-transmission/releases/latest/download/flood-for-transmission.tar.gz; \
    tar -xzf /tmp/ui.tar.gz; \
    fetch https://github.com/Secretmapper/combustion/archive/release.tar.gz; \
    tar -xzf /tmp/ui.tar.gz; \
    fetch https://github.com/endor/kettu/archive/master.tar.gz; \
    mkdir kettu; tar -xzf /tmp/ui.tar.gz --strip-components=1 -C kettu; \
    fetch https://github.com/6c65726f79/Transmissionic/releases/download/v1.8.0/Transmissionic-webui-v1.8.0.zip /tmp/transmissionic.zip; \
    unzip -q /tmp/transmissionic.zip 'web/*'; mv web transmissionic; rm /tmp/transmissionic.zip; \
    fetch https://github.com/ronggang/transmission-web-control/archive/v1.6.1-update1.tar.gz; \
    tar -xzf /tmp/ui.tar.gz; \
    mv transmission-web-control-1.6.1-update1/src transmission-web-control; \
    rm -rf transmission-web-control-1.6.1-update1 /tmp/ui.tar.gz; \
    for ui in shift flood-for-transmission combustion-release kettu transmissionic transmission-web-control; do test -s "$ui/index.html"; done

FROM haugene/transmission-base:4.1.5-ubuntu26.04 AS runtime

ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update --error-on=any && apt-get -y --with-new-pkgs upgrade \
    && apt-get install -y --no-install-recommends \
       ca-certificates dumb-init openvpn privoxy python3 \
       tzdata dnsutils iputils-ping ufw iptables nftables iproute2 procps util-linux \
       openssh-client git jq curl wget unrar unzip bc natpmpc \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -u 911 -U -G users -d /config -s /bin/false abc

COPY --from=transmission-uis --chown=0:0 /opt/transmission-ui /opt/transmission-ui
# Keep the "Original" link in Transmission Web Control working with Transmission 4.
RUN set -eu; \
    twc=/opt/transmission-ui/transmission-web-control; \
    cp -a --update=none /usr/share/transmission/public_html/. "$twc/"; \
    cp /usr/share/transmission/public_html/index.html "$twc/index.original.html"

VOLUME /data /config
# PIA's private CA is used only for the port forwarding API on the tunnel.
ADD --checksum=sha256:32e9b1d1433ea97614f2a14c6e358e3f57c0570cc9f6b2ee812699ba696c66ab \
    https://raw.githubusercontent.com/pia-foss/manual-connections/fc2dd73a1ccfb5458c56a005b4592476d12f4875/ca.rsa.4096.crt /etc/openvpn/pia-ca.crt
COPY openvpn/ /etc/openvpn/
COPY transmission/ /etc/transmission/
COPY scripts/ /etc/scripts/
COPY privoxy/scripts/ /opt/privoxy/

ENV OPENVPN_USERNAME=**None** \
    OPENVPN_PROVIDER=**None** \
    OPENVPN_OPTS= \
    GLOBAL_APPLY_PERMISSIONS= \
    TRANSMISSION_HOME=/config/transmission-home \
    TRANSMISSION_RPC_PORT=9091 \
    CREATE_TUN_DEVICE=true \
    ENABLE_UFW=false \
    UFW_ALLOW_GW_NET=false \
    UFW_EXTRA_PORTS= \
    UFW_DISABLE_IPTABLES_REJECT=false \
    PUID= \
    PGID= \
    PEER_DNS=true \
    PEER_DNS_PIN_ROUTES=true \
    DROP_DEFAULT_ROUTE= \
    WEBPROXY_ENABLED=false \
    WEBPROXY_PORT=8118 \
    WEBPROXY_USERNAME= \
    LOG_TO_STDOUT=false \
    HEALTH_CHECK_HOST=google.com \
    OPEN_FILES_LIMIT= \
    SELFHEAL=true

HEALTHCHECK --interval=1m CMD /etc/scripts/healthcheck.sh

# Pass revision as a build arg, set it as env var
ARG REVISION
ENV REVISION=${REVISION:-""}

# Compatibility with https://hub.docker.com/r/willfarrell/autoheal/
LABEL autoheal=true

# Expose ports and run

#Transmission-RPC
EXPOSE 9091
# Privoxy
EXPOSE 8118

CMD ["dumb-init", "/etc/openvpn/start.sh"]
