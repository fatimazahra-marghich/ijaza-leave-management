"""
URL configuration for config project.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import TokenRefreshView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/organisation/', include('organisation.urls')),
    path('api/users/', include('users.urls')),
    path('api/auth/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('api/assistant/', include('assistant.urls')),
    path('api/', include('conges.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)