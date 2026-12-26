param([string]$BaseUrl = "http://127.0.0.1:5000")

$ErrorActionPreference = "Stop"
$auditToken = $env:SENTINEL_AUDIT_TOKEN
if (-not $auditToken) { throw "Set SENTINEL_AUDIT_TOKEN to a fresh login access_token first." }
$BaseUrl = $BaseUrl.TrimEnd('/')

function Invoke-AuditRequest {
    param([string]$Method, [string]$Path, [int]$Expected, [string]$Body, [switch]$NoAuth)
    $requestFile = [IO.Path]::GetTempFileName()
    $headerFile = [IO.Path]::GetTempFileName()
    $responseFile = [IO.Path]::GetTempFileName()
    try {
        $curlArgs = @('-sS', '--max-time', '15', '-X', $Method, "$BaseUrl$Path",
                      '--dump-header', $headerFile, '--output', $responseFile)
        if (-not $NoAuth) { $curlArgs += @('-H', "Authorization: Bearer $auditToken") }
        if ($Body) {
            [IO.File]::WriteAllText($requestFile, $Body, [Text.UTF8Encoding]::new($false))
            $curlArgs += @('-H', 'Content-Type: application/json', '--data-binary', "@$requestFile")
        }
        & curl.exe @curlArgs
        if ($LASTEXITCODE -ne 0) { throw "curl failed for $Method $Path" }
        $headers = [IO.File]::ReadAllText($headerFile)
        $status = [int]([regex]::Matches($headers, '(?m)^HTTP/\S+\s+(\d{3})')[-1].Groups[1].Value)
        $responseBody = [IO.File]::ReadAllText($responseFile).Trim()
    } finally {
        Remove-Item -LiteralPath $requestFile, $headerFile, $responseFile
    }
    Write-Host "$Method $Path -> $status"
    if ($responseBody) { Write-Host $responseBody }
    if ($status -ne $Expected) { throw "Expected $Expected, received $status" }
    if ($responseBody) { return ($responseBody | ConvertFrom-Json) }
}

$serviceId = $null
try {
    $created = Invoke-AuditRequest POST /api/services 201 '{"name":"Replay audit service","url":"https://audit.example.test/health"}'
    $serviceId = $created.id
    if (-not $serviceId) { throw "Create response is missing id." }
    $path = "/api/services/$serviceId"
    $read = Invoke-AuditRequest GET $path 200
    if ($read.user_id -ne $created.user_id) { throw "Owner changed unexpectedly." }
    $null = Invoke-AuditRequest PATCH $path 200 '{"name":"Replay audit updated"}'
    $read = Invoke-AuditRequest GET $path 200
    if ($read.name -ne 'Replay audit updated') { throw "Update did not persist." }
    $page = Invoke-AuditRequest GET '/api/services?page=1&per_page=20' 200
    if ($null -eq $page.total -or $null -eq $page.pages -or $page.page -ne 1 -or $page.per_page -ne 20 -or @($page.items).Count -gt 20) {
        throw "Invalid pagination metadata or page size."
    }
    $null = Invoke-AuditRequest GET $path 401 -NoAuth
    foreach ($body in ('{"url":"https://example.test"}', '{"name":"Bad URL","url":"ftp://example.test"}')) {
        $failure = Invoke-AuditRequest POST /api/services 400 $body
        if ($failure.error.code -ne 'VALIDATION_ERROR') { throw "Unexpected validation error shape." }
    }
    $null = Invoke-AuditRequest DELETE $path 204
    $serviceId = $null
    $missing = Invoke-AuditRequest GET $path 404
    if ($missing.error.code -ne 'SERVICE_NOT_FOUND') { throw "Unexpected missing-service error." }
    Write-Host 'PASS: CRUD, persistence, pagination, missing auth, and validation checks.'
} finally {
    if ($serviceId) {
        $null = Invoke-AuditRequest DELETE "/api/services/$serviceId" 204
    }
}
