from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from django.conf import settings
from django.conf.urls.static import static
from events.views_share import share_event

urlpatterns = [
    # Interface d'administration de Django
    path('admin/', admin.site.urls),
    # Comptes, profils, organisateurs et packs
    path('api/auth/', include('users.urls')),
    # Paiements en ligne avec Stripe
    path('api/paiements/', include('paiements.urls')),
    # Événements, réservations, favoris et notifications
    path('api/', include('events.urls')),
    # Page de partage d'un événement sur les réseaux sociaux
    path('share/event/<int:pk>/', share_event, name='share-event'),
    
]

# Fichiers envoyés (images des événements, logos)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    urlpatterns += [re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT})]
