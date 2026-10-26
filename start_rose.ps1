# Starts Rose with the project's virtual environment.
Set-Location $PSScriptRoot
& "$PSScriptRoot\.venv\Scripts\python.exe" -m rose.main @args
