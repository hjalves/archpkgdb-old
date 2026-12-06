import pprint

from django.contrib.admin import AdminSite, ModelAdmin
from django.contrib.admin.apps import AdminConfig
from django.utils.html import format_html


class ArchPkgAdminConfig(AdminConfig):
    default_site = "archpkgdb.admin.ArchPkgAdminSite"


class ArchPkgAdminSite(AdminSite):
    site_title = "ArchPkg Database"
    site_header = "ArchPkg Database"
    index_title = "Administration"
