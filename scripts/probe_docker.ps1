$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$workspace = Join-Path $root '.stage0/中文 路径/workspace'
New-Item -ItemType Directory -Force -Path $workspace | Out-Null
Set-Content -LiteralPath (Join-Path $workspace 'input.txt') -Value 'agentforge-stage0' -NoNewline -Encoding utf8
$image = 'python:3.12.7-slim'
docker pull $image
if ($LASTEXITCODE -ne 0) { throw 'Docker image pull failed' }
$digest = docker image inspect $image --format '{{index .RepoDigests 0}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker image inspect failed' }
$code = 'from pathlib import Path; p=Path("/workspace"); assert (p/"input.txt").read_text(encoding="utf-8")=="agentforge-stage0"; (p/"output.txt").write_text("container-write-ok", encoding="utf-8")'
docker run --rm --network none --cpus 1 --memory 128m --cap-drop ALL --security-opt no-new-privileges --mount "type=bind,source=$workspace,target=/workspace" $digest python -c $code
if ($LASTEXITCODE -ne 0) { throw 'Docker mount read/write failed' }
if ((Get-Content -LiteralPath (Join-Path $workspace 'output.txt') -Raw) -ne 'container-write-ok') { throw 'Host verification failed' }
@{ status = 'passed'; image = $digest; host_path = '.stage0/中文 路径/workspace'; read = 'passed'; write = 'passed'; network = 'none' } | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $root 'docs/stage0/evidence/docker.json')
