# ARGUS - Windows Ethernet Maintenance Configuration
# Version: 1.0.0
#
# Configures a static IPv4 address for direct Ethernet
# access to the Raspberry Pi without a gateway.
#
# Run this script as Administrator.

param(
    [string]$Interface = "Ethernet",
    [string]$IPAddress = "192.168.50.2",
    [string]$SubnetMask = "255.255.255.0"
)

$ErrorActionPreference = "Stop"

# Check administrator privileges
$Principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent()
)

if (-not $Principal.IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)) {
    throw "Please run this script as Administrator."
}

# Configure static maintenance address without gateway
netsh interface ipv4 set address name="$Interface" source=static address=$IPAddress mask=$SubnetMask gateway=none

if ($LASTEXITCODE -ne 0) {
    throw "Failed to configure the maintenance address."
}

# Reset DNS server configuration
Set-DnsClientServerAddress -InterfaceAlias $Interface -ResetServerAddresses

# Display current configuration
netsh interface ipv4 show config name="$Interface"

Write-Host "Pi maintenance configuration applied."
