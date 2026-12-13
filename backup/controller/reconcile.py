import logging
import os
import time

from kubernetes import client, config, watch
from kubernetes.client.exceptions import ApiException
from urllib3.exceptions import HTTPError

GROUP, VERSION, PLURAL = "backup.example.com", "v1alpha1", "databasebackups"
NAMESPACE = os.environ.get("WATCH_NAMESPACE", "demo")
POSTGRES_IMAGE = os.environ.get("POSTGRES_IMAGE", "postgres:17-alpine")
LOG = logging.getLogger("databasebackup")

DUMP_SCRIPT = """set -eu
archive="/backups/$POD_UID.dump"
tmp="$(mktemp /backups/.dump.XXXXXX)"
trap 'rm -f "$tmp"' EXIT
pg_dump --format=custom --file="$tmp"
mv -- "$tmp" "$archive"
printf 'Backup saved: %s\\n' "$archive"
"""


def desired_spec(resource):
    spec = resource["spec"]
    return {
        "schedule": spec["schedule"],
        "timeZone": spec["timeZone"],
        "concurrencyPolicy": "Forbid",
        "jobTemplate": {"spec": {
            "backoffLimit": 1,
            "activeDeadlineSeconds": 600,
            "template": {"spec": {
                "restartPolicy": "Never",
                "automountServiceAccountToken": False,
                "containers": [{
                    "name": "pg-dump",
                    "image": POSTGRES_IMAGE,
                    "command": ["sh", "-ec", DUMP_SCRIPT],
                    "envFrom": [{"secretRef": {"name": spec["connectionSecretName"]}}],
                    "env": [{
                        "name": "POD_UID",
                        "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}},
                    }],
                    "volumeMounts": [{"name": "backups", "mountPath": "/backups"}],
                }],
                "volumes": [{
                    "name": "backups",
                    "persistentVolumeClaim": {"claimName": spec["backupPVCName"]},
                }],
            }},
        }},
    }


def matches(current, desired):
    """Compare fields managed by this controller, allowing API defaults."""
    if isinstance(desired, dict):
        return isinstance(current, dict) and all(
            matches(current.get(key), value) for key, value in desired.items()
        )
    if isinstance(desired, list):
        return isinstance(current, list) and len(current) == len(desired) and all(
            matches(a, b) for a, b in zip(current, desired)
        )
    return current == desired


def reconcile(custom, batch, serialize, query, name):
    try:
        resource = custom.get_namespaced_custom_object(**query, name=name, _request_timeout=15)
    except ApiException as error:
        if error.status == 404:
            return
        raise

    metadata = resource["metadata"]
    if metadata.get("deletionTimestamp"):
        return
    owner = {
        "apiVersion": f"{GROUP}/{VERSION}",
        "kind": "DatabaseBackup",
        "name": name,
        "uid": metadata["uid"],
        "controller": True,
    }
    desired = desired_spec(resource)
    try:
        current = batch.read_namespaced_cron_job(name, NAMESPACE, _request_timeout=15)
    except ApiException as error:
        if error.status != 404:
            raise
        batch.create_namespaced_cron_job(NAMESPACE, {
            "apiVersion": "batch/v1",
            "kind": "CronJob",
            "metadata": {"name": name, "ownerReferences": [owner]},
            "spec": desired,
        }, _request_timeout=15)
        LOG.info("Created CronJob %s/%s", NAMESPACE, name)
        return

    if not any(
        matches(serialize(ref), owner) for ref in current.metadata.owner_references or []
    ):
        LOG.warning("CronJob %s/%s belongs to another owner", NAMESPACE, name)
        return
    current_spec = serialize(current.spec)
    if not current.metadata.deletion_timestamp and not matches(current_spec, desired):
        # The resourceVersion on this read prevents overwriting a concurrent change.
        replacement = {
            "apiVersion": "batch/v1",
            "kind": "CronJob",
            "metadata": serialize(current.metadata),
            "spec": {**current_spec, **desired},
        }
        batch.replace_namespaced_cron_job(name, NAMESPACE, replacement, _request_timeout=15)
        LOG.info("Updated CronJob %s/%s", NAMESPACE, name)


def run():
    config.load_incluster_config()
    api_client = client.ApiClient()
    custom = client.CustomObjectsApi(api_client)
    batch = client.BatchV1Api(api_client)
    query = dict(group=GROUP, version=VERSION, namespace=NAMESPACE, plural=PLURAL)

    def sync(name):
        try:
            reconcile(custom, batch, api_client.sanitize_for_serialization, query, name)
        except (ApiException, HTTPError) as error:
            status = getattr(error, "status", None)
            LOG.warning("Reconciliation of %s/%s will retry (API status %s)", NAMESPACE, name, status)

    while True:
        stream = watch.Watch()
        try:
            snapshot = custom.list_namespaced_custom_object(**query, _request_timeout=15)
            for item in snapshot["items"]:
                sync(item["metadata"]["name"])
            # Repeat LIST after each watch window. This also repairs deleted CronJobs.
            for event in stream.stream(
                custom.list_namespaced_custom_object,
                **query,
                resource_version=snapshot["metadata"]["resourceVersion"],
                timeout_seconds=15,
                _request_timeout=25,
            ):
                if event["type"] in {"ADDED", "MODIFIED"}:
                    sync(event["object"]["metadata"]["name"])
        except (ApiException, HTTPError) as error:
            status = getattr(error, "status", None)
            if status != 410:
                LOG.warning("LIST/WATCH disconnected (API status %s)", status)
                time.sleep(2)
        finally:
            stream.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()
