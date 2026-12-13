param([string]$Context = 'kind-lab4', [string]$Job = 'backup-manual')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$logs = kubectl --context $Context -n demo logs "job/$Job"
$match = [regex]::Match(($logs -join "`n"), '(?m)^Backup saved: (/backups/[0-9a-f-]+\.dump)$')
if (-not $match.Success) {
    throw "No completed archive in the log for $Job."
}
$archive = $match.Groups[1].Value
$target = 'lab5_restore_' + [Guid]::NewGuid().ToString('N').Substring(0,12)

kubectl --context $Context apply -f "$PSScriptRoot/k8s/restore-client.yaml"
kubectl --context $Context -n demo wait --for=condition=Ready pod/postgres-restore-client --timeout=90s
Write-Output "Archive: $archive"
kubectl --context $Context -n demo exec postgres-restore-client -- pg_restore --list $archive
Write-Output "New empty test database: $target"
kubectl --context $Context -n demo exec postgres-restore-client -- createdb --template=template0 $target
kubectl --context $Context -n demo exec postgres-restore-client -- pg_restore --exit-on-error --single-transaction --dbname=$target $archive
kubectl --context $Context -n demo exec postgres-restore-client -- psql -X -v ON_ERROR_STOP=1 --dbname=$target -c 'SELECT current_database(); SELECT * FROM backup_probe;'
