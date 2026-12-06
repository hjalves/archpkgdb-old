from contextvars import ContextVar

from django.core.serializers.json import DjangoJSONEncoder
from django.conf.locale import de
from django.db import models
from django.utils import formats
from django.utils import timezone
from model_utils import FieldTracker


_change_timestamp = ContextVar("_change_timestamp", default=None)


class Repository(models.Model):
    name = models.CharField(max_length=255)
    arch = models.CharField(max_length=255)
    last_sync = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "repository"
        verbose_name_plural = "repositories"
        unique_together = ("name", "arch")

    def __str__(self):
        return f"{self.name}"


class RepositoryVersion(models.Model):
    repository = models.ForeignKey(
        Repository, on_delete=models.CASCADE, related_name="versions"
    )
    previous = models.OneToOneField(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="next_version",
    )
    issued_at = models.DateTimeField(default=timezone.now)
    current_until = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "repository version"
        verbose_name_plural = "repository versions"
        unique_together = ("repository", "issued_at")
        get_latest_by = "issued_at"

    def __str__(self):
        return f"{self.repository.name} - {formats.date_format(self.issued_at, 'DATETIME_FORMAT')}"


class PackageArchive(models.Model):
    name = models.CharField(max_length=255)
    version = models.CharField(max_length=255)
    arch = models.CharField(max_length=50)
    base = models.CharField(max_length=255)
    desc = models.TextField()
    size = models.BigIntegerField()
    url = models.URLField()
    filename = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64, unique=True)
    builddate = models.DateTimeField()
    packager = models.CharField(max_length=255)
    depends = models.JSONField(default=list)
    optdepends = models.JSONField(default=list)
    groups = models.JSONField(default=list)
    replaces = models.JSONField(default=list)
    provides = models.JSONField(default=list)
    conflicts = models.JSONField(default=list)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "package archive"
        verbose_name_plural = "package archives"
        indexes = [
            models.Index(fields=["first_seen"]),
            models.Index(fields=["last_seen"]),
        ]

    def __str__(self):
        return f"{self.name}-{self.version}-{self.arch}"


class RepositoryChange(models.Model):
    ACTION_ADDED = "add"
    ACTION_REMOVED = "rem"
    ACTION_UPDATED = "upd"

    ACTION_CHOICES = [
        (ACTION_ADDED, "Added"),
        (ACTION_REMOVED, "Removed"),
        (ACTION_UPDATED, "Updated"),
    ]

    version = models.ForeignKey(
        RepositoryVersion, on_delete=models.CASCADE, related_name="changes"
    )
    package = models.ForeignKey(
        PackageArchive, on_delete=models.CASCADE, related_name="changes"
    )
    # Only set for updated packages to indicate which package was replaced
    replaced_package = models.ForeignKey(
        PackageArchive,
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=3, choices=ACTION_CHOICES)

    class Meta:
        verbose_name = "repository change"
        verbose_name_plural = "repository changes"
        unique_together = ("version", "package")

    def __str__(self):
        return f"{self.get_action_display()} {self.package} in {self.version}"


class RepositorySnapshot(models.Model):
    repository = models.ForeignKey(
        Repository, on_delete=models.CASCADE, related_name="snapshots"
    )
    version = models.OneToOneField(
        RepositoryVersion, on_delete=models.CASCADE, related_name="snapshot"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "repository snapshot"
        verbose_name_plural = "repository snapshots"
        unique_together = ("repository", "version")

    def __str__(self):
        return f"{self.repository} snapshot for {self.version}"


class RepositorySnapshotEntry(models.Model):
    snapshot = models.ForeignKey(
        RepositorySnapshot, on_delete=models.CASCADE, related_name="entries"
    )
    package = models.ForeignKey(
        PackageArchive, on_delete=models.CASCADE, related_name="snapshot_entries"
    )
    change = models.ForeignKey(
        RepositoryChange, on_delete=models.CASCADE, related_name="snapshot_entries"
    )

    class Meta:
        verbose_name = "repository snapshot entry"
        verbose_name_plural = "repository snapshot entries"
        unique_together = ("snapshot", "package")

    def __str__(self):
        return f"{self.package} in {self.snapshot}"
