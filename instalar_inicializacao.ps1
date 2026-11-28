# Faz o app ligar sozinho quando voce entra no Windows (sem janela).
# Desfazer: apague "Pendencias.lnk" em shell:startup.
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $base ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { Write-Error "Nao achei $pythonw. Crie o .venv antes."; exit 1 }

$startup = [Environment]::GetFolderPath("Startup")
$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut((Join-Path $startup "Pendencias.lnk"))
$lnk.TargetPath = $pythonw
$lnk.Arguments = '"' + (Join-Path $base "iniciar.pyw") + '"'
$lnk.WorkingDirectory = $base
$lnk.Description = "Verificador de Pendencias"
$lnk.Save()

Start-Process -FilePath $pythonw -ArgumentList ('"' + (Join-Path $base "iniciar.pyw") + '"') -WorkingDirectory $base
Write-Host "Pronto. O app ja esta rodando em http://127.0.0.1:5000 e vai ligar sozinho no proximo login."
