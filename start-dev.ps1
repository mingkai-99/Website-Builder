param([switch]$NoBrowser, [switch]$Backend, [switch]$Web, [switch]$Restart)

if ($Web) {
    $ErrorActionPreference = 'Stop'
    Set-Location $PSScriptRoot
    $node = Get-Command node -ErrorAction SilentlyContinue
    if (-not $node) { throw 'Node.js is required for the local web server.' }
    & $node.Source (Join-Path $PSScriptRoot 'web\dev-server.mjs')
    if ($LASTEXITCODE -ne 0) { throw "SiteGenie web exited with code $LASTEXITCODE." }
    return
}

if ($Backend) {
    $Port = 8000
    $ErrorActionPreference = 'Stop'
    $projectDir = $PSScriptRoot
    Set-Location -LiteralPath $projectDir
    $loginUrl = "http://127.0.0.1:$Port/login"
    $healthUrl = "http://127.0.0.1:$Port/openapi.json"
    $dataDir = Join-Path $projectDir 'data'
    $venvPython = Join-Path $projectDir '.venv\Scripts\python.exe'
    $env:TABLEFRONT_DEMO_ACCOUNTS = '1'
    # Local flow preview: never upload or connect real customer domains.
    if (-not $env:SITEGENIE_LOCAL_DEMO) { $env:SITEGENIE_LOCAL_DEMO = '1' }
    if (-not $env:SITEGENIE_PUBLIC_IPV4) {
        $stagingEnvExample = Join-Path $projectDir 'deploy\staging\sitegenie-staging.env.example'
        if (Test-Path -LiteralPath $stagingEnvExample) {
            $dnsLine = Get-Content -LiteralPath $stagingEnvExample | Where-Object { $_ -match '^SITEGENIE_PUBLIC_IPV4=' } | Select-Object -First 1
            if ($dnsLine) { $env:SITEGENIE_PUBLIC_IPV4 = ($dnsLine -split '=', 2)[1].Trim() }
        }
    }

    function Test-SiteGenie {
        try {
            $info = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
            return $info.info.title -in @('webaas', 'Webass', 'WebCanvas', 'PageArc', 'SiteGenie')
        }
        catch {
            return $false
        }
    }

    function Test-PortInUse {
        $connection = [System.Net.Sockets.TcpClient]::new()
        try {
            $result = $connection.BeginConnect('127.0.0.1', $Port, $null, $null)
            return $result.AsyncWaitHandle.WaitOne(500) -and $connection.Connected
        }
        catch {
            return $false
        }
        finally {
            $connection.Dispose()
        }
    }

    if (Test-PortInUse) {
        $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop |
            Where-Object { $_.LocalAddress -in @('127.0.0.1', '0.0.0.0', '::') })
        if ($listeners.Count -eq 0) { throw "Could not identify the process using port $Port." }
        $stopIds = @()
        foreach ($listener in $listeners) {
            $server = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
            $parent = if ($server) { Get-CimInstance Win32_Process -Filter "ProcessId=$($server.ParentProcessId)" }
            $serverIsProject = $server -and $server.ExecutablePath -eq $venvPython
            $parentIsProject = $parent -and $parent.ExecutablePath -eq $venvPython -and
                $parent.CommandLine -match '(?:uvicorn\s+asgi:app|scripts\.dev_backend)'
            if (-not $server -or $server.CommandLine -notmatch '(?:uvicorn\s+asgi:app|scripts\.dev_backend)' -or
                $server.CommandLine -notmatch "--port\s+$Port(?:\s|$)" -or
                (-not $serverIsProject -and -not $parentIsProject)) {
                throw "Port $Port is running SiteGenie from an unrecognized process. Stop it manually before restarting."
            }
            $stopIds += $server.ProcessId
            $reloadChildren = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($server.ProcessId)" |
                Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match 'multiprocessing\.spawn' })
            $stopIds += @($reloadChildren | ForEach-Object { $_.ProcessId })
            if ($parentIsProject) { $stopIds += $parent.ProcessId }
        }
        Write-Host "Restarting SiteGenie on port $Port to load the latest changes..."
        foreach ($processId in ($stopIds | Select-Object -Unique)) {
            Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
        }
        $released = $false
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            if (-not (Test-PortInUse)) { $released = $true; break }
            Start-Sleep -Milliseconds 200
        }
        if (-not $released) { throw "Port $Port did not become available after stopping SiteGenie." }
    }

    if (-not (Test-Path $venvPython)) {
        Write-Host 'Creating the Python environment...'
        $python = Get-Command python -ErrorAction SilentlyContinue
        if (-not $python) { throw 'Python 3.11 or newer is required. Install Python, then run this file again.' }
        & $python.Source -m venv (Join-Path $projectDir '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
    }

    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $venvPython -c 'import fastapi, uvicorn, jinja2, multipart, psycopg' 2>$null | Out-Null
        $dependenciesReady = $LASTEXITCODE -eq 0
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    if (-not $dependenciesReady) {
        Write-Host 'Installing project requirements...'
        & $venvPython -m pip install -r (Join-Path $projectDir 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Could not install project requirements.' }
    }

    New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
    $oldPidFile = Join-Path $dataDir "server-$Port.pid"
    if (Test-Path -LiteralPath $oldPidFile) { Remove-Item -LiteralPath $oldPidFile }

    Write-Host 'Starting SiteGenie in this window...'
    Write-Host "SiteGenie will be available at $loginUrl"
    Write-Host 'Python changes restart the backend worker automatically.'
    if (-not $NoBrowser) {
        Start-Job -ScriptBlock {
            param($url, $health)
            for ($attempt = 0; $attempt -lt 40; $attempt++) {
                try {
                    $info = Invoke-RestMethod -Uri $health -TimeoutSec 2
                    if ($info.info.title -in @('webaas', 'Webass', 'WebCanvas', 'PageArc', 'SiteGenie')) {
                        Start-Process $url
                        return
                    }
                }
                catch { }
                Start-Sleep -Milliseconds 500
            }
        } -ArgumentList $loginUrl, $healthUrl | Out-Null
    }
    & $venvPython -m scripts.dev_backend --port $Port
    if ($LASTEXITCODE -ne 0) { throw "SiteGenie exited with code $LASTEXITCODE." }
    return
}


$ErrorActionPreference = 'Stop'
$projectDir = $PSScriptRoot
$backendUrl = 'http://127.0.0.1:8000/openapi.json'
$webHealthUrl = 'http://127.0.0.1:5174/__dev/health'
$webUrl = 'http://127.0.0.1:5174/login'
$backendProcess = $null
$webProcess = $null

function Test-Backend {
    try { (Invoke-RestMethod -Uri $backendUrl -TimeoutSec 2).info.title -in @('webaas', 'Webass', 'WebCanvas', 'PageArc', 'SiteGenie') }
    catch { $false }
}
function Test-Web {
    try { (Invoke-RestMethod -Uri $webHealthUrl -TimeoutSec 2).service -eq 'tablefront-dev-web' }
    catch { $false }
}
function Test-BackendReady {
    if (-not (Test-Backend)) { return $false }
    if (-not $backendProcess) { return $true }
    if ($backendProcess.HasExited) { return $false }
    $listeners = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $ownerId = $listener.OwningProcess
        for ($depth = 0; $depth -lt 6 -and $ownerId; $depth++) {
            if ($ownerId -eq $backendProcess.Id) { return $true }
            $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$ownerId"
            if (-not $owner) { break }
            $ownerId = $owner.ParentProcessId
        }
    }
    return $false
}
function Test-Listening([int]$Port) {
    [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

if ($Restart -or -not (Test-Backend)) {
    $backendScript = Join-Path $projectDir 'start-dev.ps1'
    $backendProcess = Start-Process powershell.exe -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$backendScript`" -Backend -NoBrowser" -WorkingDirectory $projectDir -WindowStyle Normal -PassThru
    Write-Host 'Backend starting on http://127.0.0.1:8000'
} else { Write-Host 'Backend already running on port 8000.' }

if (-not (Test-Web)) {
    if (Test-Listening 5174) { throw 'Port 5174 belongs to another application. Stop it before starting SiteGenie web.' }
    $webScript = Join-Path $projectDir 'start-dev.ps1'
    $webProcess = Start-Process powershell.exe -ArgumentList "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$webScript`" -Web" -WorkingDirectory $projectDir -WindowStyle Normal -PassThru
    Write-Host 'Web starting on http://127.0.0.1:5174'
} else { Write-Host 'Web already running on port 5174.' }

for ($attempt = 0; $attempt -lt 120; $attempt++) {
    if ((Test-BackendReady) -and (Test-Web)) { break }
    if (($backendProcess -and $backendProcess.HasExited) -or ($webProcess -and $webProcess.HasExited)) {
        throw 'A webaas server exited during startup. Check the backend and web terminal tabs for errors.'
    }
    Start-Sleep -Milliseconds 500
}
if (-not (Test-BackendReady) -or -not (Test-Web)) { throw 'webaas did not start. Check the backend and web terminal tabs for errors.' }
Write-Host "webaas is ready at $webUrl"
if (-not $NoBrowser) { Start-Process $webUrl | Out-Null }
