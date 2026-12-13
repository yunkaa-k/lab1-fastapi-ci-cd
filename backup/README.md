# Лабораторна робота №5 — резервне копіювання PostgreSQL

Контролер Python відстежує іменовані ресурси DatabaseBackup. Після LIST він починає WATCH з версії списку. Кожне нове вікно WATCH починається з повної звірки, тому після завершення потоку або помилки 410 контролер повторює LIST. Та сама звірка відтворює видалений CronJob. Контролер оновлює керовані поля лише за наявності змін, а перед оновленням звіряє UID власника.

Власний контролер створює CronJob, штатний контролер CronJob за розкладом створює Job, а контролер Job запускає Pod. Pod одержує параметри підключення із Secret і зберігає архів у PVC. Ім’я архіву містить UID Pod. Архів публікується під ім’ям з розширенням `.dump` лише після успіху `pg_dump`.

## Установлення

Потрібні Docker, kind, kubectl і PowerShell 7. Приклад використовує `kind-lab4` зі стандартним StorageClass. Якщо цього кластера немає, створіть його командою `kind create cluster --name lab4`. Якщо вузол зупинено, запустіть його командою `docker start lab4-control-plane` і дочекайтеся доступності API.

```powershell
./backup/install.ps1 -Context kind-lab4
```

Якщо kind відсутній у PATH, передайте `-Kind` з повним шляхом до kind.exe. Скрипт збирає образ, завантажує його в kind і розгортає окремий PostgreSQL 17 у `demo`. Для іншого кластера опублікуйте образ контролера в доступному реєстрі та вкажіть його адресу і відповідний `imagePullPolicy` у Deployment.

Скрипт один раз створює Secret `users-db-connection`, зберігаючи пароль у Kubernetes. Демонстраційні значення ключів — `PGHOST=postgres.demo.svc.cluster.local`, `PGPORT=5432`, `PGDATABASE=users`, `PGUSER=lab5`. Для `PGPASSWORD` генерується випадкове значення. Скрипт додає контрольний запис `lab5-control-record` у таблицю `backup_probe`.

## Перевірки та знімки для звіту

У PowerShell з кореня репозиторію задайте контекст і простір імен.

```powershell
$k = @('--context', 'kind-lab4', '-n', 'demo')
```

**1. Реєстрація CRD і валідація.** Збережіть список ресурсів і повідомлення `spec.schedule: Required value`. Манифест перевіряється сервером без збереження.

```powershell
kubectl @k get databasebackup,cronjob
kubectl @k create --dry-run=server -f backup/k8s/invalid-backup.yaml
```

**2. Зміна розкладу.** Покажіть попередній і новий розклад та однаковий UID.

```powershell
$cols = 'NAME:.metadata.name,SCHEDULE:.spec.schedule,UID:.metadata.uid'
kubectl @k get cronjob users-db-backup -o "custom-columns=$cols"
$current = kubectl @k get databasebackup users-db-backup -o 'jsonpath={.spec.schedule}'
$next = if ($current -eq '0 2 * * *') { '30 2 * * *' } else { '0 2 * * *' }
$patch = @{ spec = @{ schedule = $next } } | ConvertTo-Json -Compress
kubectl @k patch databasebackup users-db-backup --type merge -p $patch
kubectl @k wait "--for=jsonpath={.spec.schedule}=$next" cronjob/users-db-backup --timeout=45s
kubectl @k get cronjob users-db-backup -o "custom-columns=$cols"
```

**3. Відтворення CronJob.** Покажіть видалення, новий UID та рядок Created CronJob у журналі.

```powershell
kubectl @k get cronjob users-db-backup -o "custom-columns=$cols"
kubectl @k delete cronjob users-db-backup --cascade=orphan
kubectl @k wait --for=create cronjob/users-db-backup --timeout=45s
kubectl @k get cronjob users-db-backup -o "custom-columns=$cols"
kubectl @k logs deployment/databasebackup-controller --tail=10
```

**4. Ручна копія.** Покажіть стан Complete, PVC у стані Bound і шлях до архіву. Якщо Job `backup-manual` уже завершено, перегляньте його стан і журнал або використайте нове ім’я.

```powershell
$job = 'backup-manual'
kubectl @k create job $job --from=cronjob/users-db-backup
kubectl @k wait --for=condition=complete "job/$job" --timeout=120s
kubectl @k get "job/$job" pvc/postgres-backups
kubectl @k logs "job/$job"
```

**5. Відновлення.** Покажіть список об’єктів архіву, назву нової БД та рядок `lab5-control-record`. Скрипт створює нову порожню БД для кожного запуску.

```powershell
./backup/restore.ps1 -Context kind-lab4 -Job $job
```

**6. RBAC.** Збережіть три відповіді `yes`, `yes`, `no` в одному знімку. Команди запускаються з контексту, який дозволяє impersonation.

```powershell
$sa = 'system:serviceaccount:demo:databasebackup-controller'
kubectl @k auth can-i list databasebackups.backup.example.com --as=$sa
kubectl @k auth can-i create cronjobs.batch --as=$sa
kubectl @k auth can-i list secrets --as=$sa
```
