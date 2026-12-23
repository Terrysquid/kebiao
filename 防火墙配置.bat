@echo off
setlocal DisableDelayedExpansion
"%SystemRoot%\System32\chcp.com" 65001 >nul
set "KEBIAO_DIR=%~dp0"
set "KEBIAO_MODE=%~1"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Command ^
    "$ErrorActionPreference = 'Stop';" ^
    "try {" ^
    "    $exe = Join-Path $env:KEBIAO_DIR 'kebiao.exe';" ^
    "    if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw '请把此文件与 kebiao.exe 放在同一目录，并先完整解压。' }" ^
    "    $file = Join-Path $env:KEBIAO_DIR 'settings.json';" ^
    "    if (!(Test-Path -LiteralPath $file)) { $file = Join-Path $env:KEBIAO_DIR '_internal\examples\settings.example.json' }" ^
    "    $remote = (Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json).remote;" ^
    "    if ($remote.enabled -isnot [bool] -or !$remote.enabled) { throw '局域网管理未开启，请先在 settings.json 中将 remote.enabled 设为 true。' }" ^
    "    $port = if ($remote.PSObject.Properties['port']) { $remote.port } else { 11457 };" ^
    "    if (($port -isnot [int] -and $port -isnot [long]) -or $port -lt 1024 -or $port -gt 65535) { throw 'remote.port 应为 1024 至 65535 的整数。' }" ^
    "    $physical = (Get-NetAdapter -Physical | Where-Object Status -eq Up).ifIndex;" ^
    "    $ips = @(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | Where-Object { $_.InterfaceIndex -in $physical -and $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' });" ^
    "    if (!$ips.Count) { throw '找不到可用的局域网 IPv4 地址，请检查网线或 Wi-Fi。' }" ^
    "    $ip = $ips[0];" ^
    "    if ($ips.Count -gt 1) {" ^
    "        for ($i = 0; $i -lt $ips.Count; $i++) { Write-Host ($i + 1) $ips[$i].InterfaceAlias $ips[$i].IPAddress }" ^
    "        $choice = [int](Read-Host '请输入白板所用网卡的序号');" ^
    "        if ($choice -lt 1 -or $choice -gt $ips.Count) { throw '网卡序号无效。' }" ^
    "        $ip = $ips[$choice - 1];" ^
    "    }" ^
    "    $category = (Get-NetConnectionProfile -InterfaceIndex $ip.InterfaceIndex).NetworkCategory.ToString().Replace('DomainAuthenticated', 'Domain');" ^
    "    if ($ip.PrefixLength -lt 8) { throw '请检查网卡的子网掩码。' }" ^
    "    $bytes = ([ipaddress]$ip.IPAddress).GetAddressBytes();" ^
    "    for ($i = 0; $i -lt 4; $i++) {" ^
    "        $bits = [math]::Max(0, [math]::Min(8, $ip.PrefixLength - 8 * $i));" ^
    "        $bytes[$i] = $bytes[$i] -band (255 -shl (8 - $bits));" ^
    "    }" ^
    "    $subnet = ($bytes -join '.') + '/' + $ip.PrefixLength;" ^
    "    Write-Host '课表程序' $exe;" ^
    "    Write-Host '网卡' $ip.InterfaceAlias $category '   本地子网' $subnet;" ^
    "    Write-Host '管理地址' ('http://' + $ip.IPAddress + ':' + $port + '/');" ^
    "    Write-Host '本子网内的设备可免登录查看和修改课表、作业及名单。请仅在可信网络使用。';" ^
    "    if ($env:KEBIAO_MODE -eq '--check') { Write-Host '仅预览，未修改防火墙。'; exit 0 }" ^
    "    $user = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent();" ^
    "    if (!$user.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw '请右键点击本文件，选择“以管理员身份运行”。' }" ^
    "    $rule = @{ Name='Kebiao-LAN-HTTP'; PolicyStore='PersistentStore'; Enabled='True'; Direction='Inbound'; Action='Allow';" ^
    "        Program=$exe; Protocol='TCP'; LocalPort=$port; InterfaceAlias=$ip.InterfaceAlias; Profile=$category;" ^
    "        LocalAddress=$subnet; RemoteAddress=$subnet; EdgeTraversalPolicy='Block' };" ^
    "    if (Get-NetFirewallRule -Name $rule.Name -PolicyStore PersistentStore -ErrorAction SilentlyContinue) {" ^
    "        Set-NetFirewallRule @rule;" ^
    "    } else {" ^
    "        New-NetFirewallRule @rule -DisplayName 'Kebiao - LAN HTTP' | Out-Null;" ^
    "    }" ^
    "    Get-NetFirewallRule -Name $rule.Name -PolicyStore ActiveStore | Out-Null;" ^
    "    Write-Host '防火墙规则已配置。启动课表后，可用手机扫码访问。' -ForegroundColor Green;" ^
    "} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }"
set "result=%errorlevel%"
if /i not "%KEBIAO_MODE%"=="--check" pause
exit /b %result%
