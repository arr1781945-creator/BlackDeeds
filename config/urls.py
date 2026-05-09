"""BlackDeeds URL Configuration"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

urlpatterns = [
    path('admin/', admin.site.urls),

    # API Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # OAuth2
    path('o/', include('oauth2_provider.urls', namespace='oauth2_provider')),

    # Core APIs
    path('api/v1/auth/', include('apps.accounts.urls', namespace='accounts')),
    path('api/v1/certificates/', include('apps.certificates.urls', namespace='certificates')),
    path('api/v1/blockchain/', include('apps.blockchain.urls', namespace='blockchain')),
    path('api/v1/ipfs/', include('apps.ipfs_storage.urls', namespace='ipfs')),
    path('api/v1/zkp/', include('apps.zkp.urls', namespace='zkp')),
    path('api/v1/audit/', include('apps.audit.urls', namespace='audit')),
    path('api/v1/compliance/', include('apps.compliance.urls', namespace='compliance')),
    path('api/v1/fraud/', include('apps.fraud_detection.urls', namespace='fraud')),

    # Portal APIs
    path('api/v1/notary/', include('apps.notary.urls', namespace='notary')),
    path('api/v1/property-dev/', include('apps.property_dev.urls', namespace='property_dev')),
    path('api/v1/land-owner/', include('apps.land_owner.urls', namespace='land_owner')),
    path('api/v1/bank/', include('apps.bank.urls', namespace='bank')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
