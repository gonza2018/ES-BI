from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import InformeSemanal


class NovedadesSitemap(Sitemap):
    """/novedades/ y la página de cada informe publicado."""

    protocol = "https"
    changefreq = "weekly"

    def items(self):
        informes = list(InformeSemanal.publicados())
        return ([None] if informes else []) + informes

    def location(self, item):
        return reverse("novedades:lista") if item is None else item.get_absolute_url()

    def lastmod(self, item):
        if item is None:
            primero = InformeSemanal.publicados().first()
            return primero.fecha if primero else None
        return item.fecha
