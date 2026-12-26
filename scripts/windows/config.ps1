# Edit these paths to match where you unpacked the Windows binaries.
$OpsMindRoot   = (Resolve-Path "$PSScriptRoot\..\..").Path
$QdrantExe     = "C:\tools\qdrant\qdrant.exe"
$MinioExe      = "C:\tools\minio\minio.exe"
$MinioDataDir  = "C:\tools\minio\data"
$Neo4jHome     = "C:\tools\neo4j"          # leave as-is if you use Neo4j Desktop instead
