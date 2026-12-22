[CmdletBinding()]
param(
    [ValidateSet("linux/amd64", "linux/arm64")]
    [string]$Platform = "linux/amd64"
)

$ErrorActionPreference = "Stop"
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCommand) {
    throw "No se encontró Docker CLI. Instalá/iniciá Docker Desktop o Docker Engine y repetí."
}
& $dockerCommand.Source version *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker CLI está instalado, pero el motor no responde. Iniciá Docker y repetí."
}

$tag = "infraccionesba:0.3.0"
$destino = Join-Path $PSScriptRoot "dist"
$archivo = Join-Path $destino "infraccionesba-0.3.0.tar"
$tempId = [guid]::NewGuid().ToString("N")
$archivoTemporal = Join-Path $destino "infraccionesba-$tempId.tmp.tar"
$checksumTemporal = "$archivo.sha256.tmp"

New-Item -ItemType Directory -Force -Path $destino | Out-Null
& $dockerCommand.Source build --pull --platform $Platform --tag $tag $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw "Falló la construcción de $tag para $Platform" }

$arquitectura = & $dockerCommand.Source image inspect --format '{{.Os}}/{{.Architecture}}' $tag
if ($LASTEXITCODE -ne 0 -or $arquitectura.Trim() -ne $Platform) {
    throw "La arquitectura construida ($arquitectura) no coincide con $Platform."
}

try {
    & $dockerCommand.Source image save --output $archivoTemporal $tag
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $archivoTemporal)) {
        throw "Falló la exportación de la imagen."
    }

    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivoTemporal).Hash.ToLowerInvariant()
    [System.IO.File]::WriteAllText($checksumTemporal,
        "$hash  infraccionesba-0.3.0.tar`n", [System.Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $archivoTemporal -Destination $archivo -Force
    Move-Item -LiteralPath $checksumTemporal -Destination "$archivo.sha256" -Force
    Write-Output "Imagen: $archivo"
    Write-Output "Plataforma: $arquitectura"
    Write-Output "SHA256: $hash"
}
finally {
    Remove-Item -LiteralPath $archivoTemporal -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $checksumTemporal -Force -ErrorAction SilentlyContinue
}
