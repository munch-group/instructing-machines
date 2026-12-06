# Collect what a teaching assistant needs to see when the course environment
# will not build, into one file, diagnose-report.txt, beside this script.
#
# Run it from PowerShell (not from VS Code) with:
#
#     powershell -ExecutionPolicy Bypass -File C:\instructing-machines\diagnose.ps1
#
# It needs nothing but PowerShell, so it works when uv, Python and the course
# environment are all missing. That is the point of it: it arrives in the zip,
# before anything else is installed. `im doctor` is the better tool once the
# environment exists; this is for when it does not.
#
# It changes nothing on your machine except one thing: it runs `uv sync` once,
# with its messages turned up, which is the same command that builds the
# environment in the first place. If that works, your problem may be solved.
#
# Windows. On a Mac, use diagnose.sh instead.
#
# Written for Windows PowerShell 5.1, the one every Windows has, and kept to
# plain ASCII, because 5.1 reads a script without a byte-order mark in the
# machine's own code page.

$ErrorActionPreference = "Continue"

$Folder = Split-Path -Parent $MyInvocation.MyCommand.Path
$Report = Join-Path $Folder "diagnose-report.txt"

function Section($title) {
    ""
    "===== $title ====="
}

# The uv the course installs, then any other one on PATH.
function Find-Uv {
    $installed = Join-Path $HOME ".local\bin\uv.exe"
    if (Test-Path $installed) { return $installed }
    $onPath = Get-Command uv -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    return $null
}

# The certificate issuer a connection to a host actually sees. An antivirus or
# a proxy that inspects HTTPS shows up here under its own name (Bitdefender,
# Avast, ESET, Kaspersky, a company or university name) instead of the real
# certificate authority, and that is the most common reason the build fails.
function Get-Issuer($hostName) {
    $tcp = $null
    $ssl = $null
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.ReceiveTimeout = 15000
        $tcp.SendTimeout = 15000
        $tcp.Connect($hostName, 443)
        $accept = [System.Net.Security.RemoteCertificateValidationCallback] { param($s, $c, $ch, $e) $true }
        $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false, $accept)
        $ssl.AuthenticateAsClient($hostName)
        $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($ssl.RemoteCertificate)
        "${hostName}: $($cert.Issuer)"
    } catch {
        "${hostName}: (could not connect: $($_.Exception.Message))"
    } finally {
        if ($ssl) { $ssl.Dispose() }
        if ($tcp) { $tcp.Close() }
    }
}

function Write-Report {
    "Instructing Machines diagnostic report"
    "written $(Get-Date)"

    Section "machine"
    try {
        $os = Get-CimInstance Win32_OperatingSystem
        "$($os.Caption) $($os.Version) build $($os.BuildNumber), $($os.OSArchitecture)"
    } catch {
        [System.Environment]::OSVersion.VersionString
    }
    "PowerShell $($PSVersionTable.PSVersion)"
    "user: $env:USERNAME"
    "home: $HOME"

    Section "course folder"
    "path: $Folder"
    if ($Folder -match "OneDrive") { "WARNING: the folder is inside OneDrive" }
    if ($Folder.Contains(" ")) { "WARNING: the path has a space in it" }
    if ($Folder -match "[^\x20-\x7E]") { "WARNING: the path has letters that are not plain ASCII" }
    if ($HOME -match "[^\x20-\x7E]") { "WARNING: your user folder has letters that are not plain ASCII" }
    if ($Folder.Length -gt 60) { "WARNING: the path is $($Folder.Length) characters long" }
    foreach ($name in @("pyproject.toml", "uv.lock", ".venv")) {
        if (Test-Path (Join-Path $Folder $name)) { "has $name" } else { "MISSING $name" }
    }

    Section "free disk space"
    try {
        $drive = New-Object System.IO.DriveInfo((Split-Path -Qualifier $Folder))
        "{0}: {1:N1} GB free of {2:N1} GB" -f $drive.Name, ($drive.AvailableFreeSpace / 1GB), ($drive.TotalSize / 1GB)
    } catch {
        "(could not read: $($_.Exception.Message))"
    }

    Section "uv"
    $uv = Find-Uv
    if (-not $uv) {
        "uv was not found, in $HOME\.local\bin or on PATH"
    } else {
        "using: $uv"
        & $uv --version 2>&1 | ForEach-Object { "$_" }
        $onPath = Get-Command uv -ErrorAction SilentlyContinue
        if ($onPath) { "on PATH: $($onPath.Source)" } else { "on PATH: no" }
        ""
        "installed Pythons:"
        & $uv python list --only-installed 2>&1 | ForEach-Object { "$_" }
        ""
        "the Python uv would use here:"
        Push-Location $Folder
        & $uv python find 2>&1 | ForEach-Object { "$_" }
        Pop-Location
    }

    Section "certificates"
    Get-Issuer "pypi.org"
    Get-Issuer "files.pythonhosted.org"
    Get-Issuer "github.com"

    Section "antivirus"
    try {
        $products = Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop
        if ($products) {
            foreach ($product in $products) { $product.displayName }
        } else {
            "(none reported)"
        }
    } catch {
        "(could not ask Windows Security Center: $($_.Exception.Message))"
    }
    try {
        $mp = Get-MpPreference -ErrorAction Stop
        "Controlled Folder Access: $($mp.EnableControlledFolderAccess) (0 off, 1 on, 2 audit)"
    } catch {
        "Controlled Folder Access: (could not read)"
    }
    try {
        $sac = Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy" -ErrorAction Stop
        $state = $sac.VerifiedAndReputablePolicyState
        if ($null -eq $state) { $state = "not set" }
        "Smart App Control: $state (0 off, 1 on, 2 evaluation)"
    } catch {
        "Smart App Control: (not present)"
    }

    Section "execution policy"
    Get-ExecutionPolicy -List | Format-Table -AutoSize | Out-String -Width 120

    Section "environment variables that change what uv does"
    $vars = Get-ChildItem Env: | Where-Object {
        $_.Name -match "^(UV_|SSL_CERT|REQUESTS_CA|CURL_CA|HTTPS?_PROXY|NO_PROXY|VIRTUAL_ENV|CONDA_PREFIX|PIXI_)"
    }
    if ($vars) { foreach ($v in $vars) { "$($v.Name)=$($v.Value)" } } else { "(none)" }

    if ($uv) {
        Section "uv sync, verbose"
        & $uv sync --inexact --verbose --directory $Folder 2>&1 | ForEach-Object { "$_" }
        ""
        "uv sync exited with $LASTEXITCODE"
    }
}

Write-Report | Out-File -FilePath $Report -Encoding utf8 -Width 200

"Wrote $Report"
"Send that file to your teaching assistant, or show it to them in class."
