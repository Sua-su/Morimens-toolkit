# 단일 exe 빌드: dist\MorimensToolkit.exe
Set-Location $PSScriptRoot
& .\.venv\Scripts\pyinstaller.exe --noconfirm --onefile --windowed `
    --name MorimensToolkit `
    --icon "icon\icon.ico" `
    --add-data "icon\icon.ico;icon" `
    --add-data "data\gacha_rates.json;data" `
    --add-data "data\reference.json;data" `
    --add-data "data\season.json;data" `
    --add-data "data\map;data\map" `
    --add-data "data\links.json;data" `
    --add-data "data\codes.json;data" `
    main.py
if ($LASTEXITCODE -ne 0) { Write-Error "빌드 실패 (exit $LASTEXITCODE)"; exit $LASTEXITCODE }
Write-Host "완료: dist\MorimensToolkit.exe"
