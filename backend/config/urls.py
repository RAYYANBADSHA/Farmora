from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import path, include

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from listings import seo
from .health import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    # API docs — public in development, staff-only in production (SPECTACULAR_SETTINGS).
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    # Link previews + search engines — see listings/seo.py.
    path("share/listings/<uuid:pk>/", seo.share_listing, name="share-listing"),
    path("sitemap.xml", seo.sitemap, name="sitemap"),
    path("robots.txt", seo.robots, name="robots"),
    path("api/auth/", include("users.urls")),
    path("api/listings/", include("listings.urls")),
    path("api/listings/", include("bidding.urls")),
    path("api/notifications/", include("notifications.urls")),
    path("api/messaging/", include("messaging.urls")),
    path("api/reviews/", include("reviews.urls")),
    path("api/nutrition/", include("nutrition.urls")),
    path("api/vet/", include("vet.urls")),
    path("api/disease-detection/", include("disease_detection.urls")),
    path("api/chatbot/", include("chatbot.urls")),
    path("api/pricing/", include("pricing.urls")),
    path("api/fraud-detection/", include("fraud_detection.urls")),
    path("api/recommendations/", include("recommendations.urls")),
    path("api/payments/", include("payments.urls")),
    path("api/safety/", include("safety.urls")),
    path("api/audit/", include("audit.urls")),
]

if settings.DEBUG:
    urlpatterns += staticfiles_urlpatterns()
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)