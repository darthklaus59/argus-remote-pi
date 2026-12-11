# Independent Ethernet Maintenance Network

## Purpose

ARGUS can be maintained locally even when wireless
connectivity or captive-portal authentication fails.

A direct Ethernet connection between the Raspberry Pi
and a maintenance computer provides independent
access to SSH and local web interfaces.

No external router or internet connection is required.

## Example Network Configuration

| Parameter | Raspberry Pi | Maintenance PC |
|-----------|--------------|----------------|
| IPv4 address | 192.168.50.1 | 192.168.50.2 |
| Prefix length | 24 | 24 |
| Subnet mask | 255.255.255.0 | 255.255.255.0 |
| Default gateway | None | None |
| DNS server | None | None |

All IP addresses are examples and can be changed.

## Network Architecture

    Maintenance Computer
       192.168.50.2
             |
       Ethernet Cable
             |
       192.168.50.1
       ARGUS Raspberry Pi
             |
           wlan0
             |
       Vodafone Wi-Fi

The maintenance network must not introduce a default
route that overrides the wireless internet connection.

## Raspberry Pi Configuration

NetworkManager manages the Ethernet connection profile.

The maintenance profile requires:

- Static IPv4 address.
- Automatic connection activation.
- No default gateway.
- No DNS server.
- IPv4 never-default enabled.

## SSH Access

Example:

    ssh root@192.168.50.1

Use the account configured on the target system.

SSH key authentication is recommended.

## Advantages

- Independent access during Wi-Fi failures.
- Captive-portal troubleshooting.
- Local service diagnostics.
- Configuration and software maintenance.
- Access to local web interfaces.
- No additional wireless access point required.

## Windows Maintenance

PowerShell scripts for switching between the normal
home network and the dedicated maintenance network
are included in this directory.

- [Pi-Maintenance.ps1](Pi-Maintenance.ps1)
- [Home-Network.ps1](Home-Network.ps1)

## Security

Physical access to the Ethernet interface does not
replace authentication.

Local services must still require appropriate
authentication and authorization.

## Automated NetworkManager Setup

The setup script creates two independent Ethernet profiles:

| Parameter | Home profile | Maintenance profile |
|-----------|--------------|---------------------|
| Profile name | argus-home | argus-maintenance |
| Interface | eth0 | eth0 |
| Autoconnect | yes | yes |
| Autoconnect priority | -999 | 10 |
| IPv4 method | manual | manual |
| IPv4 address | 192.168.178.134/24 | 192.168.50.1/24 |
| Gateway | 192.168.178.1 | None |
| DNS | 192.168.178.1 | None |
| Never default | no | yes |
| IPv6 method | auto | disabled |

The maintenance profile is preferred when NetworkManager
automatically selects an Ethernet connection.

Autoconnect priority controls profile selection on the
same network interface, not IP routing priority.

### Installation

Review the example addresses before running the script.

    sudo bash setup-maintenance-network.sh

### Custom Configuration

All installation-specific parameters can be overridden
using environment variables.

| Variable | Default |
|----------|---------|
| INTERFACE | eth0 |
| MAINTENANCE_PROFILE | argus-maintenance |
| MAINTENANCE_ADDRESS | 192.168.50.1/24 |
| MAINTENANCE_PRIORITY | 10 |
| HOME_PROFILE | argus-home |
| HOME_ADDRESS | 192.168.178.134/24 |
| HOME_GATEWAY | 192.168.178.1 |
| HOME_DNS | 192.168.178.1 |
| HOME_PRIORITY | -999 |

Example using a different home network:

    sudo env \
        HOME_ADDRESS=192.168.1.100/24 \
        HOME_GATEWAY=192.168.1.1 \
        HOME_DNS=192.168.1.1 \
        bash setup-maintenance-network.sh

### Manual Profile Selection

Maintenance network:

    sudo nmcli connection up argus-maintenance

Home network:

    sudo nmcli connection up argus-home

### Verification

    nmcli connection show --active
    ip -4 address show eth0
    ip -4 route show default

### Removing the Profiles

    sudo nmcli connection delete argus-maintenance
    sudo nmcli connection delete argus-home

### Installation Precautions

- Review all IP addresses before installation.
- Ensure that the static addresses are not already in use.
- Avoid overlapping home and maintenance subnets.
- Existing profiles are not overwritten or removed.
- NetworkManager may automatically activate the new profiles.
- Prefer a local console during initial network configuration.
- Existing Ethernet profiles may influence automatic selection.

The profile parameters are based on the operational ARGUS
reference installation. The generalized setup script
requires separate runtime validation.

## Windows PowerShell Scripts

Both scripts must be executed from an elevated
PowerShell session.

### Available Scripts

| Script | Purpose |
|--------|---------|
| Pi-Maintenance.ps1 | Configure direct Raspberry Pi access |
| Home-Network.ps1 | Restore static home network settings |

### Default Configuration

| Parameter | Maintenance | Home network |
|-----------|-------------|--------------|
| Interface | Ethernet | Ethernet |
| IPv4 address | 192.168.50.2 | 192.168.178.137 |
| Subnet mask | 255.255.255.0 | 255.255.255.0 |
| Gateway | None | 192.168.178.1 |
| DNS | Reset | 192.168.178.1 |

### Usage

Switch to maintenance mode:

    .\Pi-Maintenance.ps1

Restore the home network configuration:

    .\Home-Network.ps1

### Custom Maintenance Configuration

    .\Pi-Maintenance.ps1 `
        -Interface "Ethernet 2" `
        -IPAddress "192.168.50.10"

### Custom Home Network Configuration

    .\Home-Network.ps1 `
        -Interface "Ethernet 2" `
        -IPAddress "192.168.1.100" `
        -Gateway "192.168.1.1" `
        -DnsServers "192.168.1.1"

### List Available Network Adapters

    Get-NetAdapter

### Implementation Notes

The scripts use netsh for static IPv4 configuration
and Set-DnsClientServerAddress for DNS configuration.

This approach is based on the operational Windows
maintenance configuration of the ARGUS reference
installation.

The scripts modify the selected network interface.
Existing IPv4 settings are not automatically backed up.

Home-Network.ps1 restores the configured static home
network settings, not DHCP or arbitrary previous settings.

IPv6 settings are not modified.

The parameterized versions require separate runtime
validation on Windows.
