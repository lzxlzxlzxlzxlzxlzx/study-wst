# Study check-in helper. Call it instead of hand-writing curl:
#   pwsh -NoProfile -File server\botapi.ps1 -Action vision -Path "C:\...jpg" -Question "这是什么"
#   pwsh -NoProfile -File server\botapi.ps1 -Action progress -Openid <openid>
# Prints UTF-8 text / JSON to stdout. Always exits 0 when the server answered,
# so a business error (e.g. need-task) is readable data, not a tool failure.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('vision', 'ocr', 'progress', 'digest', 'checkin', 'memo', 'memo-status',
        'pending', 'memo-digest', 'discipline', 'discipline-list', 'discipline-done', 'rules', 'media')]
    [string]$Action,
    [string]$Path,
    [string]$Question,
    [string]$Openid,
    [string]$Task,
    [string]$Note,
    [string]$Text,
    [string]$Kind = 'note',
    [string]$DueOn,
    [int]$Id = 0,
    [int]$Count = 0,
    [string]$Status = 'done',
    [string]$Rule,
    [string]$Reason,
    [string]$Tool,
    [string]$Summary,
    [int]$Minutes = 30
)

$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
try { [Console]::OutputEncoding = $utf8 } catch { }

$serverDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectDir = Split-Path -Parent $serverDir
$dataDir = Join-Path $projectDir 'data'
$token = (Get-Content (Join-Path $dataDir 'bot-token.txt') -Raw).Trim()
$base = 'http://127.0.0.1:8787'
$headers = @{ 'X-Bot-Token' = $token }
$skip = $PSVersionTable.PSVersion.Major -ge 7

function Post-Json([string]$Route, $Body) {
    $json = $Body | ConvertTo-Json -Depth 6 -Compress
    $args = @{
        Uri         = "$base$Route"
        Headers     = $headers
        Method      = 'Post'
        ContentType = 'application/json; charset=utf-8'
        Body        = [System.Text.Encoding]::UTF8.GetBytes($json)
    }
    if ($skip) { $args.SkipHttpErrorCheck = $true }
    Invoke-RestMethod @args
}

function Get-Api([string]$Route) {
    $args = @{ Uri = "$base$Route"; Headers = $headers }
    if ($skip) { $args.SkipHttpErrorCheck = $true }
    Invoke-RestMethod @args
}

$result = switch ($Action) {
    'vision' { $r = Post-Json '/api/bot/vision' @{ path = $Path; question = $Question }; if ($r.description) { $r.description } else { $r } }
    'ocr' { $r = Post-Json '/api/bot/ocr' @{ path = $Path }; if ($r.text) { $r.text } else { $r } }
    'progress' { Get-Api "/api/bot/progress?openid=$Openid" }
    'digest' { Get-Api '/api/bot/digest' }
    'rules' { Get-Api '/api/bot/rules' }
    'media' { Get-Api "/api/bot/media?minutes=$Minutes" }
    'pending' { Get-Api "/api/bot/memo/pending?openid=$Openid" }
    'checkin' {
        $form = @{ openid = $Openid; file = Get-Item $Path }
        if ($Note) { $form.note = $Note }
        if ($Task) { $form.task = $Task }
        $args = @{
            Uri     = "$base/api/bot/checkin"
            Headers = $headers
            Method  = 'Post'
            Form    = $form
        }
        if ($skip) { $args.SkipHttpErrorCheck = $true }
        Invoke-RestMethod @args
    }
    'memo' {
        $body = @{ openid = $Openid; text = $Text; kind = $Kind }
        if ($DueOn) { $body.due_on = $DueOn }
        Post-Json '/api/bot/memo' $body
    }
    'memo-status' { Post-Json '/api/bot/memo/status' @{ id = $Id; status = $Status } }
    'memo-digest' {
        $body = @{ openid = $Openid; text = $Text }
        if ($Summary) { $body.covers_until = [int]$Summary }
        Post-Json '/api/bot/memo/digest' $body
    }
    'discipline-list' { Get-Api "/api/bot/discipline?openid=$Openid" }
    # AI START
    'discipline' {
        $body = @{ openid = $Openid; rule = $Rule; reason = $Reason }
        if ($Tool) { $body.tool = $Tool }
        if ($Count -gt 0) { $body.count = $Count }
        if ($DueOn) { $body.due_on = $DueOn }
        Post-Json '/api/bot/discipline' $body
    }
    # AI END
    'discipline-done' {
        Post-Json '/api/bot/discipline/done' @{ id = $Id; done = ($Status -ne 'refused') }
    }
}

if ($result -is [string]) {
    $result
}
else {
    $result | ConvertTo-Json -Depth 6
}
