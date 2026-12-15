$ErrorActionPreference = "Stop"

$venvAdk = Join-Path $PSScriptRoot ".venv\Scripts\adk.exe"
if (-not (Test-Path $venvAdk)) {
    Write-Error "Ambiente virtual nao encontrado. Crie a .venv e instale as dependencias primeiro."
}

$envFile = Join-Path $PSScriptRoot ".env"
if (-not (Test-Path $envFile)) {
    Write-Warning "Arquivo .env nao encontrado na raiz. Copie .env.example para .env e adicione sua GOOGLE_API_KEY antes de enviar prompts."
}

& $venvAdk web $PSScriptRoot
