from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from .media import serve_media

admin.site.site_url = None

urlpatterns = [
    path('admin/', admin.site.urls),
    path('staff/', include('moderation.urls')),
    path('', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += [re_path(r"^media/(?P<folder>listings|swaps|avatars|reviews)/(?P<path>.+)$", serve_media)]
