# ARGUS - Windows Home Network Configuration
# Version: 1.0.0
#
# Restores the static IPv4 configuration for the
# normal home network after maintenance operations.
#
# Run this script as Administrator.

param(
    [string]$Interface = "Ethernet",
    [string]$IPAddress = "192.168.178.137",
    [string]$SubnetMask = "255.255.255.0",
    [string]$Gateway = "192.168.178.1",
    [string[]]$DnsServers = @("192.168.178.1")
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

# Configure static home network address
netsh interface ipv4 set address name="$Interface" source=static address=$IPAddress mask=$SubnetMask gateway=$Gateway

if ($LASTEXITCODE -ne 0) {
    throw "Failed to configure the home network address."
}

# Configure DNS servers
Set-DnsClientServerAddress -InterfaceAlias $Interface `
    -ServerAddresses $DnsServers

# Display current configuration
netsh interface ipv4 show config name="$Interface"

Write-Host "Home network configuration applied."
