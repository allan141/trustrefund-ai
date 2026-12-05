[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('dev', 'prod')]
    [string]$Environment,

    [Parameter(Mandatory = $true)]
    [ValidateSet('dev.bicepparam', 'prod.bicepparam')]
    [string]$ParameterFile
)

$ErrorActionPreference = 'Stop'
$parameterPath = Join-Path $PSScriptRoot "parameters\$ParameterFile"
if (-not (Test-Path -LiteralPath $parameterPath -PathType Leaf)) {
    throw 'The selected Bicep parameter file does not exist.'
}

$expectedEnvironment = [System.IO.Path]::GetFileNameWithoutExtension($ParameterFile)
if ($expectedEnvironment -ne $Environment) {
    throw 'The selected environment does not match the Bicep parameter file.'
}

$content = Get-Content -LiteralPath $parameterPath -Raw
function Get-BooleanParameter([string]$Name) {
    $match = [regex]::Match($content, "(?m)^param\s+$Name\s*=\s*(?<value>true|false)\s*$")
    if (-not $match.Success) {
        throw "Parameter '$Name' must be an explicit true or false literal in the parameter file."
    }
    return $match.Groups['value'].Value -eq 'true'
}

function Get-StringParameter([string]$Name) {
    $match = [regex]::Match($content, "(?m)^param\s+$Name\s*=\s*'(?<value>[^']*)'\s*$")
    if (-not $match.Success) {
        throw "Parameter '$Name' must be a string literal in the parameter file."
    }
    return $match.Groups['value'].Value
}

function Get-RequiredEnvironmentValue([string]$Name) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrWhiteSpace($value)) {
        throw "Required deployment input '$Name' is missing from the process environment."
    }
    return $value.Trim()
}

$deployWorkloads = Get-BooleanParameter 'deployWorkloads'
$deployMigrationJob = Get-BooleanParameter 'deployMigrationJob'
$enableTraffic = Get-BooleanParameter 'enableTraffic'
$resourceGroupName = Get-StringParameter 'resourceGroupName'
$alertEmail = Get-RequiredEnvironmentValue 'TRUSTREFUND_AZURE_ALERT_EMAIL'
if ($alertEmail -notmatch '^[^\s@]+@[^\s@]+\.[^\s@]+$') {
    throw 'The cost-alert email address is not valid.'
}

$adminPassword = Get-RequiredEnvironmentValue 'TRUSTREFUND_POSTGRES_ADMIN_PASSWORD'
if ($adminPassword.Length -lt 32 -or $adminPassword.Length -gt 128) {
    throw 'The PostgreSQL administrator password must contain between 32 and 128 characters.'
}

if ($enableTraffic -and -not $deployWorkloads) {
    throw 'Public traffic requires the workload module to be enabled.'
}
if ($deployWorkloads -and -not $deployMigrationJob) {
    throw 'Do not remove the migration job when deploying application workloads.'
}
if ($enableTraffic -and $Environment -eq 'dev') {
    throw 'Public traffic is prohibited for the development environment because it uses local authentication.'
}

if ($deployWorkloads -or $deployMigrationJob) {
    $releaseTag = Get-RequiredEnvironmentValue 'TRUSTREFUND_IMAGE_TAG'
    if ($releaseTag -notmatch '^[a-z0-9][a-z0-9-]{5,19}$' -or $releaseTag -eq 'phase04-placeholder') {
        throw 'The Container Apps revision suffix must be a real lowercase release identifier, not a placeholder.'
    }

    $images = if ($deployWorkloads) { @('AGENT', 'DASHBOARD', 'MCP') } else { @('AGENT') }
    foreach ($image in $images) {
        $digest = Get-RequiredEnvironmentValue "TRUSTREFUND_${image}_IMAGE_DIGEST"
        if ($digest -notmatch '^sha256:[0-9a-f]{64}$' -or $digest -eq ('sha256:' + ('0' * 64))) {
            throw "The $image image must have a non-placeholder SHA-256 OCI digest."
        }
    }
}

if ($deployWorkloads) {
    foreach ($name in 'TRUSTREFUND_ENTRA_TENANT_ID', 'TRUSTREFUND_ENTRA_CLIENT_ID') {
        $guid = Get-RequiredEnvironmentValue $name
        $parsedGuid = [guid]::Empty
        if (-not [guid]::TryParse($guid, [ref]$parsedGuid)) {
            throw "'$name' must contain a valid Entra GUID."
        }
    }

    foreach ($name in 'TRUSTREFUND_ENTRA_AUDIENCE', 'TRUSTREFUND_ENTRA_ALLOWED_TENANTS') {
        [void](Get-RequiredEnvironmentValue $name)
    }

    [void](Get-RequiredEnvironmentValue 'TRUSTREFUND_ENTRA_REQUIRED_SCOPE')

    $migrationExecution = Get-RequiredEnvironmentValue 'TRUSTREFUND_SUCCESSFUL_MIGRATION_EXECUTION_ID'
    if ($migrationExecution.Length -lt 9) {
        throw 'A successful migration execution identifier is required before application workloads are deployed.'
    }

    $jobName = "caj-trustrefund-migrate-$Environment"
    $migrationStatus = & az containerapp job execution show `
        --name $jobName `
        --resource-group $resourceGroupName `
        --job-execution-name $migrationExecution `
        --query 'properties.status' `
        --output tsv `
        --only-show-errors 2>$null
    if ($LASTEXITCODE -ne 0 -or $migrationStatus.Trim() -ne 'Succeeded') {
        throw 'Azure did not confirm a successful migration execution; application deployment is blocked.'
    }
}

Write-Output "Preflight passed for environment '$Environment'."
Write-Output "Migration job: $deployMigrationJob; application workloads: $deployWorkloads; public traffic: $enableTraffic."
Write-Output 'Required secrets, contact address, image digests and identity inputs are present; values were not printed.'
Write-Output 'The check does not deploy resources. Application deployment includes a read-only Azure query that confirms the named migration execution is Succeeded.'
