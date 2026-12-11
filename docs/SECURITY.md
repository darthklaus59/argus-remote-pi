# ARGUS Security Considerations

## Credential Management

Authentication credentials must be stored outside the repository.

The following files contain or may contain sensitive information:

- /etc/mqtt.env
- /etc/vdf-login.env
- /etc/cloudflared/config.yml
- Cloudflare tunnel credential files
- NetworkManager connection profiles
- Zigbee2MQTT configuration and network keys

Restrict access to sensitive configuration files.

Recommended permissions for credential environment files:

    chmod 600 /etc/mqtt.env
    chmod 600 /etc/vdf-login.env

Only example configuration files containing placeholder values
should be committed to the repository.

## MQTT TLS Certificate Verification

The reference Python MQTT services currently use:

    client.tls_set(cert_reqs=ssl.CERT_NONE)
    client.tls_insecure_set(True)

The Zigbee2MQTT service currently uses:

    Environment="NODE_TLS_REJECT_UNAUTHORIZED=0"

These settings disable TLS certificate verification.

Encryption alone does not provide reliable authentication
of the remote endpoint.

The reference architecture connects MQTT clients through
local Cloudflare TCP proxies. However, the Cloudflare
transport does not automatically replace MQTT server
certificate verification.

These settings are retained for compatibility with the
existing reference installation.

A verified TLS configuration must be evaluated before
general deployment.

## MQTT Authorization

ARGUS supports MQTT commands that can perform privileged
operations, including:

- System reboot
- Operating system package upgrades
- Wi-Fi network selection
- GPIO light control
- Alarm control
- RTC and system time synchronization

Restrict MQTT command topics using broker-side access
control lists.

Do not expose unrestricted MQTT command access to
untrusted clients.

## Cloudflare

Cloudflare Access policies and tunnel credentials must
be configured for each installation.

Example hostnames must be replaced with installation-specific
hostnames.

Local TCP proxies should remain bound to the loopback
interface unless another binding is explicitly required.

## Local Hardware Safety

GPIO assignments, relay polarity and connected hardware
must be reviewed before deployment.

The software alarm implementation is not a certified
security or life-safety system.

## Service Privileges

Some reference services run with root privileges because
they require access to system administration functions,
network configuration or hardware interfaces.

Reducing service privileges is a future security
improvement.

## Current Validation Status

The repository is based on an existing operational system.

Configuration changes have passed syntax checks but have
not yet completed runtime validation on the target system.

A complete source-code security audit is pending.
