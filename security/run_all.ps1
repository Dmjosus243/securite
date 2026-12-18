# KENGELA - lance tous les controles de securite en une commande.
# Perimetre : depot local et application sur localhost uniquement.
# Usage (depuis la racine du depot) : powershell -ExecutionPolicy Bypass -File security/run_all.ps1
# Prerequis : pip install -r security/requirements.txt (et backend/requirements.txt) ;
#             Node/npm pour npm audit ; Docker pour ZAP (optionnel).
# Les tests pytest n'ont pas besoin de l'API lancee : sans elle, ils construisent
# l'application en memoire sur une base temporaire (voir tests/security/conftest.py).

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Out = Join-Path $PSScriptRoot "out"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$Results = [ordered]@{}

# Dossier qui contient backend/ : racine du monorepo, ou pentanova-back_end/ dans ce clone.
$Project = $env:KENGELA_PROJECT_ROOT
if (-not $Project) {
    $Project = if (Test-Path (Join-Path $Root "backend/main.py")) { $Root } else { Join-Path $Root "pentanova-back_end" }
}
$Backend = Join-Path $Project "backend"
$Front = Join-Path $Project "frontend"
$Python = if ($env:KENGELA_PYTHON) { $env:KENGELA_PYTHON } else { "python" }

function Invoke-Check {
    param([string]$Name, [scriptblock]$Command)
    Write-Host "`n=== $Name ===" -ForegroundColor Yellow
    & $Command
    $Results[$Name] = if ($LASTEXITCODE -eq 0) { "OK" } else { "ECHEC ($LASTEXITCODE)" }
}

function Test-Tool([string]$Tool) { return [bool](Get-Command $Tool -ErrorAction SilentlyContinue) }
function Test-Module([string]$Module) {
    & $Python -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('$Module') else 1)" 2>$null
    return $LASTEXITCODE -eq 0
}

# 1. Tests pytest de securite (un test par verification, echec = faille ouverte)
Invoke-Check "pytest tests/security" {
    Push-Location $Root
    & $Python -m pytest tests/security -q -rs -p no:cacheprovider | Tee-Object (Join-Path $Out "pytest.txt")
    Pop-Location
}

# 2. bandit : analyse statique du code Python (severite haute)
if (Test-Module "bandit") {
    Invoke-Check "bandit" { & $Python -m bandit -r $Backend -lll -f txt -o (Join-Path $Out "bandit.txt") }
} else { $Results["bandit"] = "ABSENT (pip install bandit)" }

# 3. pip-audit : dependances Python vulnerables (interroge la base publique, lecture seule)
$Req = Join-Path $Backend "requirements.txt"
if ((Test-Module "pip_audit") -and (Test-Path $Req)) {
    Invoke-Check "pip-audit" { & $Python -m pip_audit -r $Req --desc | Tee-Object (Join-Path $Out "pip-audit.txt") }
} else { $Results["pip-audit"] = "ABSENT (pip install pip-audit, ou backend/requirements.txt)" }

# 4. npm audit : dependances du frontend
if ((Test-Tool "npm") -and (Test-Path (Join-Path $Front "package.json"))) {
    Invoke-Check "npm audit" {
        Push-Location $Front; npm audit --audit-level=critical | Tee-Object (Join-Path $Out "npm-audit.txt"); Pop-Location
    }
} else { $Results["npm audit"] = "ABSENT (npm ou frontend/package.json)" }

# 5. semgrep : regles python, react, secrets (sans telemetrie)
if (Test-Tool "semgrep") {
    Invoke-Check "semgrep" {
        semgrep scan --config p/python --config p/react --config p/secrets --metrics off --error --quiet `
            --output (Join-Path $Out "semgrep.txt") $Project
    }
} else { $Results["semgrep"] = "ABSENT (pip install semgrep)" }

# 6. OWASP ZAP baseline : mode passif, localhost uniquement (API :8000 et frontend :5173 lances)
if (Test-Tool "docker") {
    foreach ($Target in @("http://host.docker.internal:8000/api/health", "http://host.docker.internal:5173")) {
        $Name = "ZAP baseline " + ([uri]$Target).Port
        Invoke-Check $Name {
            docker run --rm -v "${Out}:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable `
                zap-baseline.py -t $Target -r ("zap-baseline-" + ([uri]$Target).Port + ".html") -I
        }
    }
} else { $Results["ZAP baseline"] = "ABSENT (Docker requis)" }

Write-Host "`n=== Resume ===" -ForegroundColor Yellow
$Results.GetEnumerator() | ForEach-Object { "{0,-28} {1}" -f $_.Key, $_.Value }
Write-Host "Rapports detailles : $Out"
