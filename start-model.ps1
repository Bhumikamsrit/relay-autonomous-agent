# Launch a configured model in this process only; no key is written to disk.
Set-Location $PSScriptRoot
$env:RELAY_MODEL_URL = Read-Host "Trusted chat-completions endpoint URL (HTTPS or localhost HTTP)"
$env:RELAY_MODEL_NAME = Read-Host "Model name"
$secure = Read-Host "API key (leave empty for local models)" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $env:RELAY_MODEL_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
try {
  if (Get-Command py -ErrorAction SilentlyContinue) { py -m relay.server }
  else { python -m relay.server }
} finally { Remove-Item Env:RELAY_MODEL_KEY -ErrorAction SilentlyContinue }
