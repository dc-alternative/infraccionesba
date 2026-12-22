$ErrorActionPreference = "Stop"
$tag = "infraccionesba:0.1.0"
$destino = Join-Path $PSScriptRoot "dist"
$archivo = Join-Path $destino "infraccionesba-0.1.0.tar"

docker build --pull --tag $tag $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw "Falló la construcción de $tag" }

New-Item -ItemType Directory -Force -Path $destino | Out-Null
docker image save --output $archivo $tag
if ($LASTEXITCODE -ne 0) { throw "Falló la exportación de $archivo" }

$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivo).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText("$archivo.sha256", "$hash  infraccionesba-0.1.0.tar`n")
Write-Output "Imagen: $archivo"
Write-Output "SHA256: $hash"
