# ARGUS Cloudflare Connectivity

## Overview

ARGUS uses Cloudflare for two independent communication
paths:

- Outbound MQTT communication with a remote MQTT broker.
- Remote access to services running on the ARGUS system.

No inbound router port forwarding is required for these
Cloudflare communication paths.

## Systemd Services

| Service | Purpose |
|---------|---------|
| cloudflared.service | Remote access tunnel |
| cloudflared-mqtt.service | Local MQTT TCP proxy |
| cloudflared-mqtts.service | Local MQTT TLS proxy |

## Outbound MQTT Communication

The Cloudflare Access TCP proxies provide local endpoints
for MQTT applications running on ARGUS.

| Local endpoint | Remote hostname | Protocol |
|----------------|-----------------|----------|
| 127.0.0.1:18831 | mqtt.example.com | MQTT TCP |
| 127.0.0.1:18830 | mqtts.example.com | MQTT TLS |

The remote hostnames must be configured on the Cloudflare
side of the MQTT broker installation.

The ARGUS Python MQTT services use port 18830 by default.

The local MQTT applications do not need to establish
Cloudflare connections themselves.

## Remote Access Tunnel

The ARGUS tunnel provides remote access to local services.

| Example hostname | Local service |
|------------------|---------------|
| argus.example.com | ssh://localhost:22 |
| z2m.example.com | http://localhost:8080 |
| app.example.com | http://localhost:8000 |

The final ingress rule returns HTTP status 404 for
unmatched requests.

## Configuration

A configuration template is provided:

    config.yml.example

The target configuration path is:

    /etc/cloudflared/config.yml

Installation-specific requirements:

- Cloudflare account.
- Configured Cloudflare Tunnel.
- Tunnel identifier.
- Tunnel credential file.
- Configured DNS hostnames.
- Appropriate Cloudflare Access policies.

The MQTT proxy hostnames must also be updated in:

    cloudflared-mqtt.service
    cloudflared-mqtts.service

The tunnel configuration on ARGUS does not replace the
remote tunnel configuration required by the MQTT broker.

## Tunnel Credentials

Tunnel credentials are installation-specific and must
never be committed to the repository.

Example credential path:

    /etc/cloudflared/YOUR_TUNNEL_ID.json

Restrict access to credential files.

## Cloudflared Installation

Cloudflared is an external dependency and is not included
in this repository.

The reference installation uses:

    /usr/local/bin/cloudflared

The following path is also available as a symbolic link:

    /usr/bin/cloudflared

The supplied systemd service files use both paths.

Verify the binary location before installing the services.

## Tunnel Readiness Monitoring

The Vodafone login helper uses the following local
readiness endpoint:

    http://127.0.0.1:20241/ready

The endpoint is used as an indicator of Cloudflare
tunnel connectivity.

The reference installation listens on 127.0.0.1:20241.
The configuration template explicitly defines this
metrics listener to provide a predictable readiness
endpoint.

Tunnel readiness does not necessarily confirm that every
remote application is operational.

## Service Diagnostics

Check the installed Cloudflared version:

    cloudflared --version

Check service status:

    systemctl status cloudflared.service
    systemctl status cloudflared-mqtt.service
    systemctl status cloudflared-mqtts.service

Inspect service logs:

    journalctl -u cloudflared.service -n 100 --no-pager
    journalctl -u cloudflared-mqtt.service -n 100 --no-pager
    journalctl -u cloudflared-mqtts.service -n 100 --no-pager

Check listening TCP ports:

    ss -lntp | grep cloudflared

Check the readiness endpoint:

    curl -fsS http://127.0.0.1:20241/ready

Validate the tunnel ingress configuration:

    cloudflared --config /etc/cloudflared/config.yml tunnel ingress validate

## UUGear Web Interface

The UUGear Web Interface requires a WebSocket connection.

A separate document describes the dynamic WebSocket
hostname modification used by the ARGUS installation:

[UUGear WebSocket Fix](../../power-management/wittypi/uwi/UWI-WEBSOCKET-FIX.md)

Remote WebSocket access through HTTPS may require
additional protocol handling.

## Security

Configure appropriate Cloudflare Access policies before
publishing local services.

A configured tunnel hostname alone does not guarantee
that access is restricted to authorized users.

Keep local MQTT proxies bound to the loopback interface.

MQTT TLS certificate verification is currently disabled
in the reference MQTT applications.

See [Security Considerations](../../docs/SECURITY.md).

## Validation Status

The configuration template is based on the existing
ARGUS reference installation.

Hostnames and tunnel credentials have been replaced
with placeholders.

The generalized configuration requires separate
installation and runtime validation.
