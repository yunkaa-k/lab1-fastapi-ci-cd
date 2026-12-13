# FastAPI Items — лабораторна робота №4

Лабораторна робота №5 — [резервне копіювання PostgreSQL у Kubernetes](backup/README.md).

Вебінтерфейс показує записи та дозволяє їх створювати, редагувати й видаляти. Він звертається до FastAPI за відносним шляхом `/api/items`. У Kubernetes Traefik спрямовує `/` до frontend, а `/api` до backend. Backend працює з PostgreSQL через SQLAlchemy. PostgreSQL працює у StatefulSet з PVC, а окремий Job застосовує міграції Alembic.

## Перевірка та пакування Helm Chart

```bash
helm lint k8s/webapp --strict
helm template lab k8s/webapp -n webapp-lab
helm package k8s/webapp --destination dist
helm show chart dist/webapp-0.1.0.tgz
```

Версії пакета та застосунку задано в `Chart.yaml`. Тег образів налаштовує `imageTag` у values. Для локальних образів використовується `k8s/local-values.yaml`.

## Розгортання в kind

Команди нижче призначені для Git Bash. Потрібні Docker Desktop, kind, kubectl і Helm 3. Кластер `lab4` створюється один раз. Якщо він уже є, починай зі збирання образів. У прикладі використано стандартний StorageClass kind.

```bash
kind create cluster --name lab4 --wait 120s

docker build -t yunkaaz/fastapi-ci-cd-lab1:lab4-local .
docker build -t yunkaaz/fastapi-ci-cd-lab1-frontend:lab4-local frontend
docker build -f Dockerfile.migrations -t yunkaaz/fastapi-ci-cd-lab1-migrations:lab4-local .
kind load docker-image --name lab4 \
  yunkaaz/fastapi-ci-cd-lab1:lab4-local \
  yunkaaz/fastapi-ci-cd-lab1-frontend:lab4-local \
  yunkaaz/fastapi-ci-cd-lab1-migrations:lab4-local

helm repo add traefik https://traefik.github.io/charts
helm repo update traefik
helm upgrade --install traefik traefik/traefik --version 43.2.0 --kube-context kind-lab4 \
  -n ingress-system --create-namespace -f k8s/traefik-values.yaml --wait
```

Перед першою установкою створи namespace та Secret з паролем PostgreSQL. При оновленні використовуй уже створений Secret: початкова ініціалізація БД зберігається на PVC.

```bash
kubectl --context kind-lab4 create namespace webapp-lab
read -rs -p 'Пароль PostgreSQL: ' LAB4_DB_PASSWORD
printf '\n'
kubectl --context kind-lab4 -n webapp-lab create secret generic webapp-db \
  --from-literal="password=$LAB4_DB_PASSWORD"
unset LAB4_DB_PASSWORD

helm upgrade --install lab k8s/webapp --kube-context kind-lab4 \
  -n webapp-lab -f k8s/local-values.yaml --wait --wait-for-jobs --timeout 5m
```

Можна встановити chart із `dist/webapp-0.1.0.tgz`, передавши його замість `k8s/webapp`. Для встановлення з опублікованих Docker Hub образів пропусти локальне збирання та параметр `-f k8s/local-values.yaml` і передай `--set imagePullPolicy=Always`. Для приватних репозиторіїв додай наявний registry Secret до `imagePullSecrets`.

## Показ роботи та скриншоти

В окремому терміналі запусти перенаправлення порту контролера й залиш цей термінал відкритим.

```bash
kubectl --context kind-lab4 -n ingress-system port-forward svc/traefik 8080:80
```

1. Відкрий `http://localhost:8080`. Створи запис, зміни його назву та онови сторінку. Зніми список зі збереженим записом і форму під час редагування. За потреби окремо покажи видалення.
2. Зніми стан Helm release та ресурсів Kubernetes. На знімку мають бути `deployed`, працюючі Pod, `Complete` для Job, `Bound` для PVC та правило Ingress.

   ```bash
   helm status lab --kube-context kind-lab4 -n webapp-lab
   kubectl --context kind-lab4 -n webapp-lab get deploy,sts,pods,svc,job,pvc,ingress
   ```

3. Зніми логи Job. Замінюй `lab-migrate-1` іменем із попередньої команди, якщо номер ревізії відрізняється.

   ```bash
   kubectl --context kind-lab4 -n webapp-lab logs job/lab-migrate-1 -c alembic
   ```

4. Зніми `helm lint` та `helm package` з розділу вище. У GitHub Actions відкрий успішний запуск **Lab 4 - Application and Helm CI** і зніми три завдання збірки, завдання `helm-chart` та артефакт `helm-webapp`. У Docker Hub зніми три репозиторії з опублікованими тегами.

Після push до `feature/*` і `bugfix/*` CI зберігає Docker-образи як окремі артефакти. Push до `main` публікує тег `latest`. Коли workflow доступний у гілці за замовчуванням, його також можна запустити з **Run workflow** та увімкнути `publish_images`, щоб опублікувати три образи з тегом SHA коміту. Для публікації потрібні `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` і право запису до всіх трьох репозиторіїв. Для встановлення образів з тегом коміту передай `--set-string imageTag=<SHA>`. Helm-архів завантажується в артефакти кожного успішного запуску.

## Початковий API з лабораторної роботи №1

A simple REST API to manage items. It implements CRUD operations, JSON responses, appropriate HTTP statuses, OpenAPI and Swagger UI. Without database settings, the API keeps data in memory for the original Lab 1 workflow. For a database-backed local run, set `DATABASE_URL` (for example using the `postgresql+psycopg` driver) and run `alembic upgrade head` before starting the API.

## Technologies

- Python 3.12
- FastAPI and Uvicorn
- Pytest and HTTPX
- Docker
- GitHub, Azure DevOps Pipelines, Docker Hub

## Project structure

- `app/main.py` — REST endpoints
- `app/models.py` — request and response models
- `app/repository.py` — in-memory item repository
- `tests/test_repository.py` — unit tests
- `tests/test_api.py` — HTTP and OpenAPI tests
- `Dockerfile` — Docker container configuration
- `azure-pipelines.yml` — automatic build, test and publish pipeline

## Run locally

```bash
python -m venv .venv
```

Activate the environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on Linux/macOS:

```bash
source .venv/bin/activate
```

Install the dependencies and start the service:

```bash
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Swagger UI: http://127.0.0.1:8000/docs

OpenAPI JSON: http://127.0.0.1:8000/openapi.json

## API endpoints

| HTTP method | Path | Behavior | Expected status |
| --- | --- | --- | --- |
| GET | `/api/items` | List all items | 200 |
| GET | `/api/items/{id}` | Get item by ID | 200 / 404 |
| POST | `/api/items` | Create an item | 201 / 422 |
| PUT | `/api/items/{id}` | Update an item | 200 / 404 / 422 |
| DELETE | `/api/items/{id}` | Delete an item | 204 / 404 |

Example POST request JSON:

```json
{
  "name": "Notebook",
  "description": "For university"
}
```

## Run tests

```bash
python -m pytest -q
```

## Build and run the Docker image

```bash
docker build -t fastapi-ci-cd-lab1:latest .
docker run --rm -p 8000:8000 fastapi-ci-cd-lab1:latest
```

Swagger UI in the Docker container: http://localhost:8000/docs

## Configure automatic CI in Azure DevOps

1. Create a GitHub repository and push this project to the `main` branch.
2. Create a **public or private** Docker Hub repository named `fastapi-ci-cd-lab1`.
3. In Azure DevOps, create a project. Add a **Docker Registry** service connection for Docker Hub named `dockerhub-connection` (use a Docker Hub access token where supported).
4. Open `azure-pipelines.yml` and replace `YOUR_DOCKERHUB_USERNAME` with your own Docker Hub username.
5. Create a new Azure Pipeline from your GitHub repository using the existing `azure-pipelines.yml` file. Authorize the service connection when requested.
6. Ensure the Azure DevOps organization has permission to run a Microsoft-hosted agent (or configure a self-hosted agent if required).
7. Push changes to `main`: the pipeline checks Python code, runs tests, builds a Docker image with `latest` and `Build.BuildId` tags, and pushes both to Docker Hub.

**Important:** Never commit Docker Hub passwords or tokens to your GitHub repository.

## Limitations

Items are stored in memory, so all items are lost whenever the server restarts. This is allowed for Laboratory Work 1.

CI/CD pipeline successfully configured with Azure DevOps.
