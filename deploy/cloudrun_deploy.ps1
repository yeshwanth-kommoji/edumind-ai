<#
.SYNOPSIS
Deploys EduMind AI to Google Cloud Run using configuration from .env.
#>
param(
    [string]$ServiceName = "edumind-ai",
    [string]$Region = "us-central1"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    Write-Error "Google Cloud SDK (gcloud) is not installed or not in PATH. Install from https://cloud.google.com/sdk/docs/install"
}

$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) ".env"
if (-not (Test-Path $envFile)) {
    Write-Error "Missing .env file. Copy .env.example to .env and fill in Firebase & Gemini settings."
}

$envMap = @{}
Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#")) { return }
    $parts = $line -split "=", 2
    if ($parts.Count -eq 2) {
        $envMap[$parts[0].Trim()] = $parts[1].Trim()
    }
}

$projectId = $envMap["FIREBASE_PROJECT_ID"]
if (-not $projectId) {
    Write-Error "FIREBASE_PROJECT_ID must be set in .env before deploying to Cloud Run."
}
if (-not $envMap["GEMINI_API_KEY"]) {
    Write-Error "GEMINI_API_KEY must be set in .env before deploying to Cloud Run."
}

gcloud config set project $projectId
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

$envVars = @(
    "ENVIRONMENT=production",
    "EDUMIND_DEV_AUTH=false",
    "FIREBASE_PROJECT_ID=$($envMap['FIREBASE_PROJECT_ID'])",
    "FIREBASE_STORAGE_BUCKET=$($envMap['FIREBASE_STORAGE_BUCKET'])",
    "FIREBASE_WEB_API_KEY=$($envMap['FIREBASE_WEB_API_KEY'])",
    "FIREBASE_AUTH_DOMAIN=$($envMap['FIREBASE_AUTH_DOMAIN'])",
    "FIREBASE_MESSAGING_SENDER_ID=$($envMap['FIREBASE_MESSAGING_SENDER_ID'])",
    "FIREBASE_APP_ID=$($envMap['FIREBASE_APP_ID'])",
    "GEMINI_API_KEY=$($envMap['GEMINI_API_KEY'])",
    "GEMINI_MODEL=$($envMap['GEMINI_MODEL'])"
) -join ","

gcloud run deploy $ServiceName `
    --source (Split-Path $PSScriptRoot -Parent) `
    --platform managed `
    --region $Region `
    --allow-unauthenticated `
    --set-env-vars $envVars
