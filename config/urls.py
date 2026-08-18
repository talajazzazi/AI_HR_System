"""
Root URL configuration for the AI-HRMS project.

All API routes live under `/api/` and are defined in `core/urls.py`.
During development we also serve uploaded media (resumes) directly.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
]

# Serve uploaded resume files while DEBUG is on.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
