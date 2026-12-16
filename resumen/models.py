"""Resumen económico diario: una página por día hábil en /resumen/AAAA-MM-DD/.

Lo carga una tarea programada (lunes a viernes, 7:00) por la API con token (ver views.publicar),
o a mano desde el admin. El texto se escribe en Markdown y se guarda también convertido a HTML
limpio (sin scripts ni estilos), que es lo que muestra la página.
"""
import re
from datetime import timedelta

import markdown
import nh3
from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

ETIQUETAS_PERMITIDAS = {
    "h2", "h3", "h4", "p", "br", "hr", "ul", "ol", "li", "strong", "em", "blockquote", "a", "code",
    "table", "thead", "tbody", "tr", "th", "td", "sup", "sub",
}


ITEM_DE_LISTA = re.compile(r"^\s*(?:[-*+]|\d+\.)\s")


def separar_listas(texto):
    """Agrega la línea en blanco que Markdown exige antes de una lista (p. ej. «**En 30 segundos**» y debajo «- ...»)."""
    lineas, anterior = [], ""
    for linea in (texto or "").replace("\r\n", "\n").split("\n"):
        if ITEM_DE_LISTA.match(linea) and anterior.strip() and not ITEM_DE_LISTA.match(anterior) \
                and not anterior.startswith((" ", "\t")):
            lineas.append("")
        lineas.append(linea)
        anterior = linea
    return "\n".join(lineas)


def markdown_a_html(texto):
    """Markdown → HTML seguro. El título (# ...) lo pone la plantilla: un # del texto baja a h2."""
    html = markdown.markdown(separar_listas(texto), extensions=["tables", "sane_lists"], output_format="html")
    html = html.replace("<h1>", "<h2>").replace("</h1>", "</h2>")
    return nh3.clean(
        html,
        tags=ETIQUETAS_PERMITIDAS,
        attributes={"a": {"href", "title"}, "th": {"align"}, "td": {"align"}},
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener nofollow",
    )


class ResumenDiario(models.Model):
    fecha = models.DateField("fecha", unique=True, default=timezone.localdate,
                             help_text="Un resumen por día. Define la dirección: /resumen/AAAA-MM-DD/.")
    titulo = models.CharField("título", max_length=110,
                              help_text="Lo que aparece en Google. Ideal: hasta 70 caracteres, con el tema del día.")
    descripcion = models.CharField("descripción", max_length=200,
                                   help_text="1 o 2 frases (hasta 160 caracteres ideal). Se usa en Google y al compartir.")
    contenido = models.TextField("contenido (Markdown)",
                                 help_text="Texto del resumen en Markdown: ## subtítulos, - viñetas, | tablas |, > recuadros.")
    contenido_html = models.TextField("contenido HTML", blank=True, editable=False)
    version_corta = models.TextField("versión corta para redes", blank=True,
                                     help_text="Texto listo para WhatsApp, Facebook, Instagram o X. No se publica en la página.")
    notas_revision = models.TextField("notas para revisar", blank=True,
                                      help_text="Datos sin verificar y diferencias [Dif.]. No se publica.")
    publicado = models.BooleanField("publicado", default=True)
    creado = models.DateTimeField("creado", auto_now_add=True)
    actualizado = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "resumen diario"
        verbose_name_plural = "resúmenes diarios"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y} · {self.titulo}"

    @classmethod
    def publicados(cls):
        return cls.objects.filter(publicado=True, fecha__lte=timezone.localdate())

    def get_absolute_url(self):
        return reverse("resumen:detalle", args=[self.fecha.isoformat()])

    def es_nuevo(self, hoy=None):
        hoy = hoy or timezone.localdate()
        return timedelta(0) <= hoy - self.fecha <= timedelta(days=settings.DIAS_NUEVO_RESUMEN)

    def palabras(self):
        return len(strip_tags(self.contenido_html).split())

    def save(self, *args, **kwargs):
        self.contenido_html = markdown_a_html(self.contenido)
        super().save(*args, **kwargs)


class SerieIndicador(models.Model):
    """Serie histórica de un indicador del cuadro (ver resumen/indicadores.py). datos = [["AAAA-MM-DD", valor], ...]."""

    slug = models.SlugField("indicador", max_length=40, unique=True)
    datos = models.JSONField("datos", default=list, blank=True)
    actualizado = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "serie de indicador"
        verbose_name_plural = "series de indicadores"
        ordering = ["slug"]

    def __str__(self):
        return self.slug

    @property
    def ultimo(self):
        return self.datos[-1] if self.datos else None
