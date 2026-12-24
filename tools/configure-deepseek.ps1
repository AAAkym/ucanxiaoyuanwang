# Use Windows PowerShell under the same account that starts the dashboard.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$folder = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\private\agent'))
$path = Join-Path $folder 'deepseek.dpapi'
$secret = Read-Host 'New DeepSeek API key (hidden)' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $bytes = [Text.Encoding]::UTF8.GetBytes([Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim())
    if ($bytes.Length -lt 16 -or $bytes[0] -ne 115 -or $bytes[1] -ne 107 -or $bytes[2] -ne 45) {
        throw 'Invalid key format. Existing configuration has not been changed.'
    }
    $blob = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    [IO.Directory]::CreateDirectory($folder) | Out-Null
    [IO.File]::WriteAllBytes($path, $blob)
    Write-Host 'Configuration saved for the current Windows user. Restart the campus API to apply.'
} finally {
    if ($bytes) { [Array]::Clear($bytes, 0, $bytes.Length) }
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    $secret.Dispose()
}
