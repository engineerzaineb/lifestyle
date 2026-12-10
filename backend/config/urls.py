from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from django.conf import settings
from django.conf.urls.static import static
from events.views_share import share_event

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('users.urls')),
    path('api/paiements/', include('paiements.urls')),
    path('api/', include('events.urls')),
    path('share/event/<int:pk>/', share_event, name='share-event'),
    
]

# Servir les fichiers media (images des événements, logos)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # Démonstration avec DEBUG=False (tunnel ngrok) : Django sert encore les images,
    # mais n'affiche plus le détail des erreurs aux visiteurs.
    urlpatterns += [re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT})]