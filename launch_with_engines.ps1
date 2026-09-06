$enginePython = Join-Path $PSScriptRoot '.venv-engines/Scripts/pythonw.exe'
if (-not (Test-Path -LiteralPath $enginePython)) {
    throw 'Create .venv-engines and install requirements-engines.txt first.'
}
Start-Process -FilePath $enginePython -ArgumentList ('"' + (Join-Path $PSScriptRoot 'Geant4Builder.pyw') + '"') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
