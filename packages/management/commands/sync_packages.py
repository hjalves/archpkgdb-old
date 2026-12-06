import datetime
from collections import defaultdict
import time

from django.db import transaction
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

import logging
import requests

from packages.models import (
    Repository,
    RepositoryVersion,
    PackageArchive,
    RepositoryChange,
)
from packages.services import generate_snapshot

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Sync package information"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.snapshot = defaultdict(dict)
        self.snapshot_version = {}

    def add_arguments(self, parser):
        parser.add_argument(
            "repos",
            type=str,
            help="Repositories to sync packages from (i.e. core, extra) separated by commas",
        )
        parser.add_argument(
            "--arch",
            type=str,
            default="x86_64",
            help="Architecture to sync packages for",
        )
        parser.add_argument(
            "--archive", type=str, help="Sync packages for a specific date (YYYY-MM-DD)"
        )
        parser.add_argument(
            "--archive-end",
            type=str,
            help="Sync packages up to a specific date (YYYY-MM-DD)",
        )
        parser.add_argument(
            "--ignore-errors",
            action="store_true",
            help="Ignore fetch errors during package sync",
        )

    def handle(self, *args, **options):
        repos = options["repos"].split(",")
        arch = options.get("arch")
        archive = options.get("archive")
        archive_end = options.get("archive_end")
        ignore_errors = options.get("ignore_errors")

        if archive:
            try:
                archive = datetime.datetime.strptime(archive, "%Y-%m-%d").date()
            except ValueError:
                raise CommandError("Invalid archive date format. Use YYYY-MM-DD.")
        if archive_end:
            try:
                archive_end = datetime.datetime.strptime(archive_end, "%Y-%m-%d").date()
            except ValueError:
                raise CommandError("Invalid archive end date format. Use YYYY-MM-DD.")

        if archive and archive_end:
            log.info(
                f"Syncing repositories {repos} for archive date range {archive} to {archive_end}"
            )
            sync_dates = [
                archive + datetime.timedelta(days=i)
                for i in range((archive_end - archive).days + 1)
            ]
        elif archive:
            log.info(f"Syncing repositories {repos} for archive date {archive}")
            sync_dates = [archive]
        elif archive_end:
            raise CommandError("Archive end date specified without a start date.")
        else:
            log.info(f"Syncing repositories {repos} for the latest packages")
            sync_dates = ["current"]

        session = requests.Session()

        for sync_date in sync_dates:
            if sync_date != "current":
                sync_timestamp = datetime.datetime.combine(
                    sync_date,
                    datetime.time(hour=12, minute=0),
                    tzinfo=datetime.timezone.utc,
                )
            else:
                sync_timestamp = timezone.now()

            for repo in repos:
                if sync_date != "current":
                    endpoint = f"/archive/{repo}/" + sync_date.strftime("%Y/%m/%d")
                else:
                    endpoint = f"/packages/{repo}"

                repository, _ = Repository.objects.get_or_create(name=repo, arch=arch)
                if repository.last_sync and sync_timestamp <= repository.last_sync:
                    log.info(
                        f"Repository {repo} is already up to date for date {sync_date}"
                    )
                    continue

                log.info(f"Syncing repository {repo} for date {sync_date}")
                packages = self.fetch_packages(session, endpoint, ignore_errors)
                if packages is not None:
                    with transaction.atomic():
                        self.sync_packages(repository, packages, sync_timestamp)

    def fetch_packages(self, session, endpoint, ignore_errors=False, retries=3):
        while True:
            try:
                with session.get(settings.PYALPM_API_BASE_URL + endpoint) as response:
                    response.raise_for_status()
                    data = response.json()
                    return data.get("packages", [])
            except requests.RequestException as e:
                if retries > 0:
                    log.warning(
                        f"Failed to fetch {endpoint}, retrying... "
                        f"({retries} tries left): {e}"
                    )
                    time.sleep(1)  # Wait for 1 second before retrying
                    retries -= 1
                else:
                    log.error(f"Failed to fetch {endpoint}: {e}")
                    if not ignore_errors:
                        raise CommandError(f"Failed to fetch {endpoint}: {e}")
                    return None

    def create_repository_version(self, repository, sync_timestamp):
        previous_version = (
            RepositoryVersion.objects.filter(
                repository=repository, issued_at__lt=sync_timestamp
            )
            .order_by("-issued_at")
            .first()
        )
        if previous_version is not None:
            assert repository.last_sync == previous_version.current_until, (
                f"Repository last_sync ({repository.last_sync}) does not match "
                f"previous version current_until ({previous_version.current_until})"
            )

        version, _ = RepositoryVersion.objects.get_or_create(
            repository=repository,
            issued_at=sync_timestamp,
            defaults={"previous": previous_version, "current_until": sync_timestamp},
        )
        assert version.previous == previous_version
        return version

    def generate_snapshot(self, version):
        if not version:
            return {}
        log.debug(f"Generating snapshot for version {version.id}")
        package_ids = generate_snapshot(version, write=False)
        snapshot = PackageArchive.objects.filter(id__in=package_ids).values_list(
            "name", "id"
        )
        return dict(snapshot)

    def sync_packages(self, repository, packages, sync_timestamp):
        version = self.create_repository_version(repository, sync_timestamp)

        # Add packages to the PackageArchive table
        log.debug(f"Adding {len(packages)} packages to PackageArchive table")
        PackageArchive.objects.bulk_create(
            [
                PackageArchive(
                    name=package["name"],
                    version=package["version"],
                    arch=package["arch"],
                    base=package["base"],
                    desc=package["desc"],
                    size=package["size"],
                    url=package["url"],
                    filename=package["filename"],
                    sha256=package["sha256"],
                    builddate=datetime.datetime.fromtimestamp(
                        package["builddate"], tz=datetime.timezone.utc
                    ),
                    packager=package["packager"],
                    depends=package.get("depends", []),
                    optdepends=package.get("optdepends", []),
                    groups=package.get("groups", []),
                    replaces=package.get("replaces", []),
                    provides=package.get("provides", []),
                    conflicts=package.get("conflicts", []),
                    first_seen=sync_timestamp,
                    last_seen=sync_timestamp,
                )
                for package in packages
            ],
            ignore_conflicts=True,  # ignore conflicts if the package already exists
        )

        # Update last_seen for existing PackageArchive entries
        qs = PackageArchive.objects.filter(
            sha256__in=[package["sha256"] for package in packages]
        )
        qs.update(last_seen=sync_timestamp)

        # If there's no cached repository state, initialize it with the previous version
        cached_version = self.snapshot_version.get(repository.id)
        if cached_version is None:
            self.snapshot[repository.id] = self.generate_snapshot(version.previous)
            self.snapshot_version[repository.id] = version.previous_id

        # Ensure the cached repository state version matches the previous version of
        # the current repository version
        # cached_version = self.snapshot_version.get(repository.id)
        # assert cached_version == version.previous_id, (
        #     f"Repository state cache version mismatch for {repository}: "
        #     f"expected {version.previous_id}, got {cached_version}"
        # )

        packages_state = {
            package["name"]: package["id"] for package in qs.values("name", "id")
        }
        changes_count = self.create_package_changes(version, packages_state)

        if changes_count == 0:
            # Delete current repository_version, keep using the previous one
            previous = version.previous
            version.delete()
            version = previous

        if version:
            version.current_until = sync_timestamp
            version.save()

        self.snapshot_version[repository.id] = version and version.id

        if repository.last_sync is None or sync_timestamp > repository.last_sync:
            repository.last_sync = sync_timestamp
            repository.save()

        log.debug(
            f"Repository {repository.name} synced successfully at {sync_timestamp}"
        )

    def create_package_changes(self, version, current_state):
        repository = version.repository
        previous_state = self.snapshot[repository.id]

        changes = []
        for name, package_id in current_state.items():
            if name not in previous_state:
                changes.append(
                    RepositoryChange(
                        version=version,
                        package_id=package_id,
                        action=RepositoryChange.ACTION_ADDED,
                    )
                )
            elif previous_state[name] != package_id:
                previous_package_id = previous_state[name]
                changes.append(
                    RepositoryChange(
                        version=version,
                        package_id=package_id,
                        replaced_package_id=previous_package_id,
                        action=RepositoryChange.ACTION_UPDATED,
                    )
                )
        for name, package_id in previous_state.items():
            if name not in current_state:
                changes.append(
                    RepositoryChange(
                        version=version,
                        package_id=package_id,
                        action=RepositoryChange.ACTION_REMOVED,
                    )
                )
        log.debug(
            f"Creating {len(changes)} package changes for repo version {version.id}"
        )
        RepositoryChange.objects.bulk_create(changes, ignore_conflicts=True)
        self.snapshot[repository.id] = current_state
        return len(changes)
