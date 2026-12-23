from django.contrib import admin
from django.urls import include, path

from capsules import pages

admin.site.site_header = "Vœux12"
admin.site.site_title = "Vœux12"

urlpatterns = [
    path("", pages.index, name="index"),
    path("sw.js", pages.service_worker, name="service-worker"),
    path("api/", include("capsules.urls")),
    path("admin/", admin.site.urls),
]
