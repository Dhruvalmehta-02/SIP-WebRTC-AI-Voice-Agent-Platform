# Run as Administrator: right-click PowerShell -> Run as administrator
# Then:  cd path\to\sip-ai-voice-agent\scripts
#        .\fix-windows-rtp.ps1

#Requires -RunAsAdministrator

$ErrorActionPreference = "Stop"

Write-Host "Adding Windows Firewall rules for SIP/RTP (Docker + Zoiper)..." -ForegroundColor Cyan

$rules = @(
    @{
        Name     = "SIP-AI Asterisk SIP UDP 5060"
        Port     = 5060
        Protocol = "UDP"
    },
    @{
        Name     = "SIP-AI Asterisk SIP TCP 5060"
        Port     = 5060
        Protocol = "TCP"
    },
    @{
        Name     = "SIP-AI Asterisk RTP UDP 10000-10100"
        Port     = "10000-10100"
        Protocol = "UDP"
    },
    @{
        Name     = "SIP-AI Backend RTP UDP 20000-20100"
        Port     = "20000-20100"
        Protocol = "UDP"
    }
)

foreach ($rule in $rules) {
    $existing = Get-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue
    if ($existing) {
        Remove-NetFirewallRule -DisplayName $rule.Name
    }
    New-NetFirewallRule `
        -DisplayName $rule.Name `
        -Direction Inbound `
        -Action Allow `
        -Protocol $rule.Protocol `
        -LocalPort $rule.Port `
        -Profile Any | Out-Null
    Write-Host "  OK: $($rule.Name)" -ForegroundColor Green
}

# Allow Docker Desktop (RTP often blocked without this on WSL2/Hyper-V setups)
$dockerExe = "${env:ProgramFiles}\Docker\Docker\resources\com.docker.backend.exe"
if (Test-Path $dockerExe) {
    $dockerRule = "SIP-AI Docker Desktop Backend"
    Get-NetFirewallRule -DisplayName $dockerRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule `
        -DisplayName $dockerRule `
        -Direction Inbound `
        -Action Allow `
        -Program $dockerExe `
        -Profile Any | Out-Null
    Write-Host "  OK: Docker Desktop program rule" -ForegroundColor Green
}

Write-Host ""
Write-Host "Firewall rules applied." -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "  1. In Zoiper, change account server from 127.0.0.1 to 192.168.1.3 (your LAN IP)"
Write-Host "  2. Restart Asterisk:  docker compose restart asterisk"
Write-Host "  3. Re-register Zoiper, dial 200 - you should hear a tone"
Write-Host ""
