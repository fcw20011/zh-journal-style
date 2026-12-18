[CmdletBinding()]
param([switch]$Preview, [switch]$Strict, [switch]$Rehash)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.runtime/Scripts/python.exe'
$journal = Join-Path $PSScriptRoot 'zh-journal-style/scripts/journal.py'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw '未找到本地 Python 环境。请先按 README.md 安装依赖。'
}
$flags = @()
if ($Preview) { $flags += '--dry-run' }
if ($Strict) { $flags += '--strict' }
if ($Rehash) { $flags += '--rehash' }
$before = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
    & $python -B -X utf8 $journal --root $PSScriptRoot sync @flags
    if ($LASTEXITCODE -ne 0) { throw '导入未完成。请查看上方提示。' }
} finally {
    [Console]::OutputEncoding = $before
}
