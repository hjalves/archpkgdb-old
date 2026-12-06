from django.db import transaction

import logging

from packages.models import (
    RepositoryVersion,
    RepositoryChange,
    RepositorySnapshot,
    RepositorySnapshotEntry,
)

log = logging.getLogger(__name__)


def generate_snapshot(version, write=False):
    log.info(f"Generating snapshot for version {version}")
    versions = (
        RepositoryVersion.objects.filter(repository=version.repository)
        .filter(issued_at__lte=version.issued_at)
        .order_by("issued_at")
    )

    snapshot = {}
    for v in versions:
        changes = v.changes.all()
        for change in changes:
            if change.action == RepositoryChange.ACTION_ADDED:
                snapshot[change.package_id] = change.id
            elif change.action == RepositoryChange.ACTION_REMOVED:
                snapshot.pop(change.package_id, None)
            elif change.action == RepositoryChange.ACTION_UPDATED:
                snapshot[change.package_id] = change.id

    packages = len(snapshot)
    log.debug(f"Snapshot contains {packages} packages")

    if write:
        with transaction.atomic():
            existing = RepositorySnapshot.objects.filter(
                repository=version.repository, version=version
            ).first()
            if existing:
                log.info(f"Deleting existing snapshot for version {version}")
                existing.delete()

            snapshot_obj = RepositorySnapshot.objects.create(
                repository=version.repository,
                version=version,
            )
            RepositorySnapshotEntry.objects.bulk_create(
                [
                    RepositorySnapshotEntry(
                        snapshot=snapshot_obj,
                        package_id=package_id,
                        change_id=change_id,
                    )
                    for package_id, change_id in snapshot.items()
                ]
            )
        log.debug(f"Created snapshot for version {version}")

    return snapshot
