# Local demo runner (production mode).   ./run.ps1 setup | ingest | api | web | stop | test
param([ValidateSet('setup', 'ingest', 'api', 'web', 'stop', 'test')][string]$Task = 'setup')

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Invoke-Step([scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Command" }
}

switch ($Task) {
    'setup' {
        if (-not (Test-Path .env)) { Copy-Item .env.example .env }
        $content = Get-Content .env -Raw
        if ($content -match '(?m)^JWT_SECRET_KEY=[ \t]*\r?$') {
            $secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLower()
            $content -replace '(?m)^JWT_SECRET_KEY=[ \t]*(?=\r?$)', "JWT_SECRET_KEY=$secret" | Set-Content .env -NoNewline
        }
        Invoke-Step { uv sync }
        Invoke-Step { bun install --cwd web }
        Invoke-Step { docker compose up -d --wait }
        Write-Host "`nDone. Fill OPENAI_API_KEY, DEEPSEEK_API_KEY, COHERE_API_KEY in .env, then: ./run.ps1 ingest"
    }
    'ingest' {
        Invoke-Step { docker compose up -d --wait }
        if (-not (Test-Path data/corpus/documents.jsonl)) { Invoke-Step { uv run python -m src.ingest.crawl } }
        Invoke-Step { uv run python -m src.ingest.pipeline --reset }
    }
    'api' {
        Invoke-Step { docker compose up -d --wait }
        Invoke-Step { uv run uvicorn src.main:app --host 127.0.0.1 --port 27480 }
    }
    'web' {
        Invoke-Step { bun run --cwd web build }
        Invoke-Step { bun run --cwd web start }
    }
    'stop' { Invoke-Step { docker compose stop } }
    'test' { Invoke-Step { uv run pytest } }
}
