from django.conf import settings
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from concursos import interesse, novidades, views

urlpatterns = [
    path(settings.LEXPUBLI_ADMIN_PATH, include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("webhooks/changedetection/", views.webhook_changedetection, name="webhook_changedetection"),
    path("interesse/confirmar/<uuid:token>/", interesse.confirmar, name="interesse_confirmar"),
    path("interesse/sair/<uuid:token>/", interesse.sair, name="interesse_sair"),
    path("interesse/sair/<uuid:token>/ofertas/", interesse.sair, {"ofertas": True}, name="interesse_sair_ofertas"),
    path("interesse/<slug:slug>/", interesse.pedir, name="interesse_pedir"),
    path("interesse/<slug:slug>/enviado/", interesse.enviado, name="interesse_enviado"),
    path("novidades.xml", novidades.NovidadesFeed(), name="novidades"),
    path("privacidade/", views.privacidade, name="privacidade"),
    path("sitemap.xml", sitemap),
    path("robots.txt", views.robots_txt),
]

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [path("", include(wagtail_urls))]
