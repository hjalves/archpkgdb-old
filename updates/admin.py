from django.contrib import admin

from .models import RepositoryDatabase


@admin.register(RepositoryDatabase)
class RepositoryDatabaseAdmin(admin.ModelAdmin):
    list_display = ("name", "arch", "etag", "last_modified", "fetch_time")
    search_fields = ("name", "arch")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
