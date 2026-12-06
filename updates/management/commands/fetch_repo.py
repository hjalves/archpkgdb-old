import datetime
import logging
from email.utils import format_datetime, parsedate_to_datetime
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

import requests

from updates.models import RepositoryDatabase

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Fetch repository"

    def add_arguments(self, parser):
        parser.add_argument(
            "repos",
            type=str,
            help="Repository to fetch, separated by commas",
        )
        parser.add_argument(
            "--arch",
            type=str,
            default="x86_64",
            help="Architecture to fetch repositories for",
        )

    def handle(self, *args, **options):
        if options["repos"] == "all":
            repos = settings.ALL_REPOS
        else:
            repos = options["repos"].split(",")
        arch = options.get("arch")

        log.info("Fetching repositories: %s for architecture: %s", repos, arch)
        try:
            session = requests.Session()
            dir_name = datetime.datetime.now().strftime("%Y%m%d-%H%M")
            directory = settings.REPO_DB_PATH / dir_name
            directory.mkdir(parents=True, exist_ok=True)

            for repo in repos:
                self.handle_repo(repo.strip(), arch, session, directory)
        finally:
            # check if there's .tmp files and remove them
            for tmp_file in directory.glob("*.tmp"):
                tmp_file.unlink()
            # check if directory is empty and remove it if it is
            if not any(directory.iterdir()):
                directory.rmdir()

    def handle_repo(self, repo, arch, session, directory):
        repo_db, _ = RepositoryDatabase.objects.get_or_create(name=repo, arch=arch)

        headers = {}
        if repo_db.etag:
            headers["If-None-Match"] = repo_db.etag
        if repo_db.last_modified:
            headers["If-Modified-Since"] = format_datetime(
                repo_db.last_modified.astimezone(datetime.timezone.utc), usegmt=True
            )

        download_url = repo_db.download_url()
        filepath = directory / f"{repo}.db"
        tmp_filepath = directory / f"{repo}.db.tmp"

        with session.get(download_url, headers=headers, stream=True) as response:
            if not response.ok:
                log.error(
                    "Failed to fetch repository %s: http %s", repo, response.status_code
                )
                # Read the response body to release the connection
                _ = response.content
                return

            if response.status_code == 304:
                log.debug("Repository %s not modified since last fetch", repo)
                # Read the response body to release the connection
                _ = response.content
                repo_db.fetch_time = timezone.now()
                repo_db.save()
                return

            log.debug("Fetching repository %s from URL: %s", repo, download_url)
            with open(tmp_filepath, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

        os.replace(tmp_filepath, filepath)

        last_modified = response.headers.get("Last-Modified")
        if last_modified:
            last_modified = parsedate_to_datetime(last_modified)
            assert timezone.is_aware(last_modified), (
                "Last-Modified header is not timezone aware"
            )
            os.utime(filepath, (last_modified.timestamp(), last_modified.timestamp()))

        repo_db.etag = response.headers.get("ETag") or ""
        repo_db.last_modified = last_modified
        repo_db.fetch_time = timezone.now()
        repo_db.save()
