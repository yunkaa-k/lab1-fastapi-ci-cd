param([string]$Context = 'kind-lab4', [string]$Kind = 'kind')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

if ($Context -notlike 'kind-*' -or $PSVersionTable.PSVersion.Major -lt 7) {
    throw 'Use PowerShell 7 and an explicit kind-* context.'
}

$root = $PSScriptRoot
$manifests = Join-Path $root 'k8s'
$cluster = $Context.Substring(5)
kubectl --context $Context get --raw=/readyz
kubectl --context $Context create namespace demo --dry-run=client -o yaml |
    kubectl --context $Context apply -f -

$existing = kubectl --context $Context -n demo get secret users-db-connection --ignore-not-found -o name
if (-not $existing) {
    $password = [Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
    @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{ name = 'users-db-connection' }
        stringData = @{
            PGHOST = 'postgres.demo.svc.cluster.local'
            PGPORT = '5432'
            PGDATABASE = 'users'
            PGUSER = 'lab5'
            PGPASSWORD = $password
        }
    } | ConvertTo-Json -Compress | kubectl --context $Context -n demo create -f -
}

kubectl --context $Context apply -f "$manifests/databasebackup-crd.yaml" -f "$manifests/postgres.yaml" -f "$manifests/storage.yaml"
kubectl --context $Context wait --for=condition=Established crd/databasebackups.backup.example.com --timeout=60s
docker build -t databasebackup-controller:lab5 "$root/controller"
& $Kind load docker-image --name $cluster databasebackup-controller:lab5
kubectl --context $Context apply -f "$manifests/controller.yaml" -f "$manifests/databasebackup.yaml"
kubectl --context $Context -n demo rollout restart deployment/databasebackup-controller
kubectl --context $Context -n demo rollout status deployment/databasebackup-controller --timeout=120s
kubectl --context $Context -n demo rollout status statefulset/postgres --timeout=180s
kubectl --context $Context -n demo exec postgres-0 -- psql -X -v ON_ERROR_STOP=1 -U lab5 -d users -c "CREATE TABLE IF NOT EXISTS backup_probe (id integer PRIMARY KEY, label text NOT NULL); INSERT INTO backup_probe VALUES (1, 'lab5-control-record') ON CONFLICT (id) DO UPDATE SET label = EXCLUDED.label; SELECT * FROM backup_probe;"
