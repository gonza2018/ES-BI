from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import ResumenDiario


class ResumenSitemap(Sitemap):
    """/resumen/ y la página de cada día publicado."""

    protocol = "https"
    changefreq = "daily"

    def items(self):
        resumenes = list(ResumenDiario.publicados())
        return ([None] if resumenes else []) + resumenes

    def location(self, item):
        return reverse("resumen:lista") if item is None else item.get_absolute_url()

    def lastmod(self, item):
        if item is None:
            primero = ResumenDiario.publicados().first()
            return primero.actualizado if primero else None
        return item.actualizado
