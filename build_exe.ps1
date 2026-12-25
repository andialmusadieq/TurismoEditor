# Build portable Windows executable: dist\TurismoEditor.exe
$ErrorActionPreference = "Stop"

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "Virtual environment not found at .\.venv\. Create it and run: pip install -e `".[dev,build]`""
}

Write-Host "Running pytest before build..."
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) {
    throw "Tests failed; aborting build."
}

Write-Host "Building dist\TurismoEditor.exe with PyInstaller..."
& $py -m PyInstaller --clean --noconfirm turismo_editor.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

$exe = Get-Item "dist\TurismoEditor.exe"
$hash = (Get-FileHash -Path $exe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$shaFile = "$($exe.FullName).sha256"
Set-Content -Path $shaFile -Value "$hash *$($exe.Name)" -Encoding ascii
Write-Host ("Built {0} ({1:N2} MB)" -f $exe.FullName, ($exe.Length / 1MB))
Write-Host ("SHA-256: {0} -> {1}" -f $hash, $shaFile)
