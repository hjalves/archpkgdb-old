from django.contrib import admin
from django.utils.html import format_html, format_html_join

from .models import (
    Repository,
    PackageArchive,
    RepositoryChange,
    RepositoryVersion,
    RepositorySnapshot,
    RepositorySnapshotEntry,
)


@admin.register(Repository)
class RepositoryAdmin(admin.ModelAdmin):
    list_display = ("name", "arch", "last_sync")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("name", "arch")


class RepositoryChangeInline(admin.TabularInline):
    model = RepositoryChange
    readonly_fields = ("version", "action", "package", "replaced_package")
    can_delete = False
    extra = 0


@admin.register(RepositoryVersion)
class RepositoryVersionAdmin(admin.ModelAdmin):
    inlines = [RepositoryChangeInline]
    list_display = (
        "repository",
        "issued_at",
        "current_until",
        "added",
        "removed",
        "updated",
        "previous",
        "created_at",
    )
    readonly_fields = (
        "added",
        "removed",
        "updated",
        "created_at",
    )
    list_filter = ("repository", "issued_at")
    search_fields = ("repository__name",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def added(self, obj):
        return obj.changes.filter(action=RepositoryChange.ACTION_ADDED).count()

    def removed(self, obj):
        return obj.changes.filter(action=RepositoryChange.ACTION_REMOVED).count()

    def updated(self, obj):
        return obj.changes.filter(action=RepositoryChange.ACTION_UPDATED).count()


@admin.register(PackageArchive)
class PackageArchiveAdmin(admin.ModelAdmin):
    date_hierarchy = "first_seen"
    list_display = ("__str__", "name", "version", "arch", "first_seen", "last_seen")
    list_filter = ("arch", "first_seen", "last_seen")
    readonly_fields = ("created_at", "first_seen", "last_seen")
    search_fields = ("name", "filename")
    ordering = ("name", "version", "arch")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(RepositoryChange)
class RepositoryChangeAdmin(admin.ModelAdmin):
    list_display = ("version", "repository", "action", "package", "replaced_package")
    list_filter = (
        "action",
        "version__repository",
    )
    search_fields = ("package__name", "version__repository__name")

    def repository(self, obj):
        return obj.version.repository.name

    repository.admin_order_field = "version__repository"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(RepositorySnapshot)
class RepositorySnapshotAdmin(admin.ModelAdmin):
    list_display = ("repository", "version", "entries_count", "created_at")
    list_filter = ("repository",)
    search_fields = ("repository__name",)
    readonly_fields = ("entries_count",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def entries_count(self, obj):
        return obj.entries.count()
