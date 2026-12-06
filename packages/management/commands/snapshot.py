from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

import logging

from packages.models import Repository
from packages.services import generate_snapshot

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Generate a snapshot of package information"

    def add_arguments(self, parser):
        parser.add_argument(
            "repos",
            type=str,
            help="Repositories to generate snapshots for, separated by commas",
        )
        parser.add_argument(
            "--arch",
            type=str,
            default="x86_64",
            help="Architecture to generate snapshots for",
        )

    def handle(self, *args, **options):
        repos = options["repos"].split(",")
        arch = options.get("arch")
        for repo in repos:
            repository = Repository.objects.get(name=repo, arch=arch)
            latest_version = repository.versions.latest()
            snapshot = generate_snapshot(latest_version, write=False)
            log.info(
                f"Generated snapshot for repository {repo} with {len(snapshot)} packages"
            )
