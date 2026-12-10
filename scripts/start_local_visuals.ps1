param([string]$EngineRoot = (Join-Path $PSScriptRoot '../../local-image-engine'))
$ErrorActionPreference = 'Stop'
$engine = [IO.Path]::GetFullPath($EngineRoot)
$python = Join-Path $engine '.venv/Scripts/python.exe'
$main = Join-Path $engine 'ComfyUI/main.py'
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $main)) {
    throw 'Falta el motor local. Sigue docs/local-visuals.md para prepararlo.'
}
$userDir = Join-Path $engine 'user'
New-Item -ItemType Directory -Path $userDir -Force | Out-Null
$env:HF_HOME = Join-Path $engine 'cache/huggingface'
$env:TORCH_HOME = Join-Path $engine 'cache/torch'
& $python $main --listen 127.0.0.1 --port 8188 --lowvram --offline --disable-all-custom-nodes --disable-auto-launch --user-directory $userDir
