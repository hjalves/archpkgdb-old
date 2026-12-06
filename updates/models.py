from django.conf import settings
from django.db import models
from string import Template


class RepositoryDatabase(models.Model):
    name = models.CharField(max_length=255)
    arch = models.CharField(max_length=255, default="x86_64")
    etag = models.CharField(max_length=255, blank=True)  # ETag header
    last_modified = models.DateTimeField(null=True, blank=True)  # Last-Modified header
    fetch_time = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("name", "arch")
        verbose_name = "repository database"
        verbose_name_plural = "repository databases"

    def __str__(self):
        return f"{self.name} ({self.arch})"

    def base_url(self):
        return Template(settings.REPO_SERVER).substitute(repo=self.name, arch=self.arch)

    def download_url(self):
        return f"{self.base_url()}/{self.name}.db"
