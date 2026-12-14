"""Informes semanales en PDF (órdenes O-005 y O-005b): se descargan desde la portada y desde /novedades/.

Hay dos series: «Novedades de la semana» (Santiago del Estero frente al NOA y al país) y
«Fragilidad financiera» (el informe del Índice de Fragilidad). Los PDF viven en el disco de datos
(settings.INFORMES_ROOT), nunca en el repositorio ni en /media/, y solo se sirven por la vista de descarga.
"""
import os
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse
from django.utils import timezone

PDF_MAX_BYTES = 5 * 1024 * 1024
PNG_MAX_BYTES = 2 * 1024 * 1024
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"


class AlmacenInformes(FileSystemStorage):
    """Guarda en settings.INFORMES_ROOT, leído en cada uso (así los tests pueden cambiarlo)."""

    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.INFORMES_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):  # no hay URL pública directa: se descarga por la vista
        raise ValueError("Los informes se sirven solo por /novedades/<slug>/descargar/.")


almacen_informes = AlmacenInformes()


def _cabecera(archivo, n):
    archivo.seek(0)
    inicio = archivo.read(n)
    archivo.seek(0)
    return inicio


def validar_pdf(archivo):
    if archivo.size > PDF_MAX_BYTES:
        raise ValidationError("El PDF pesa más de 5 MB.")
    if _cabecera(archivo, 5) != b"%PDF-":
        raise ValidationError("El archivo no es un PDF.")


def validar_png(archivo):
    if archivo.size > PNG_MAX_BYTES:
        raise ValidationError("La miniatura pesa más de 2 MB.")
    if _cabecera(archivo, 8) != FIRMA_PNG:
        raise ValidationError("La miniatura tiene que ser PNG (ideal 1200×630).")


def ruta_pdf(instancia, nombre):
    return f"{instancia.serie}/{instancia.fecha:%Y}/{instancia.nombre_descarga}"


def ruta_miniatura(instancia, nombre):
    return f"{instancia.serie}/{instancia.fecha:%Y}/{instancia.nombre_descarga[:-4]}_miniatura.png"


class InformeSemanal(models.Model):
    SERIES = [("novedades", "Novedades de la semana"), ("fragilidad", "Fragilidad financiera")]
    PREFIJOS = {"novedades": "Novedades", "fragilidad": "Fragilidad_financiera"}

    serie = models.CharField("serie", max_length=20, choices=SERIES, default="novedades")
    titulo = models.CharField("título", max_length=200)
    slug = models.SlugField("identificador", max_length=80, unique=True, blank=True,
                            help_text="Se completa solo con la serie y la fecha.")
    fecha = models.DateField("fecha de publicación", default=timezone.localdate)
    periodo_cubierto = models.CharField("período cubierto", max_length=80, blank=True,
                                        help_text="Ej.: «Semana del 7 al 11 de diciembre de 2026».")
    resumen = models.CharField("resumen", max_length=280, blank=True,
                               help_text="Hasta 280 caracteres. Se usa en la tarjeta de la portada y al compartir.")
    archivo = models.FileField("PDF", upload_to=ruta_pdf, storage=almacen_informes, validators=[validar_pdf],
                               help_text="PDF de hasta 5 MB. Se guarda en el disco de datos.")
    miniatura = models.FileField("miniatura (PNG 1200×630)", upload_to=ruta_miniatura, storage=almacen_informes,
                                 validators=[validar_png], blank=True)
    paquete = models.ForeignKey("portal.Paquete", verbose_name="tablero relacionado", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="informes",
                                help_text="Si se elige, el tablero en /datos/ muestra el botón «Descargar informe».")
    publicado = models.BooleanField("publicado", default=True)
    descargas = models.PositiveIntegerField("descargas", default=0, editable=False)
    creado = models.DateTimeField("creado", auto_now_add=True)
    actualizado = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "informe semanal"
        verbose_name_plural = "informes semanales"
        ordering = ["-fecha", "-creado"]

    def __str__(self):
        return f"{self.titulo} ({self.fecha:%d/%m/%Y})"

    @classmethod
    def publicados(cls):
        return cls.objects.filter(publicado=True)

    @property
    def nombre_descarga(self):
        return f"{self.PREFIJOS.get(self.serie, 'Informe')}_{self.fecha:%Y-%m-%d}.pdf"

    def es_nuevo(self, hoy=None):
        hoy = hoy or timezone.localdate()
        return timedelta(0) <= hoy - self.fecha <= timedelta(days=settings.DIAS_NUEVO_NOVEDADES)

    def get_absolute_url(self):
        return reverse("novedades:detalle", args=[self.slug])

    def save(self, *args, **kwargs):
        if not self.slug:
            base = f"{self.serie}-{self.fecha:%Y-%m-%d}"
            slug, n = base, 2
            while InformeSemanal.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def contar(self, tipo):
        return self.eventos.filter(tipo=tipo).count()


class EventoNovedad(models.Model):
    """Contador propio (O-005b): sin IP, sin cookies nuevas, sin datos personales."""

    TIPOS = [("descarga", "Descarga"), ("vista_pagina", "Vista de la página"),
             ("compartir_whatsapp", "Compartir por WhatsApp"), ("compartir_facebook", "Compartir por Facebook")]
    ORIGENES = [("portada", "Portada"), ("novedades", "Novedades"), ("pagina_informe", "Página del informe"),
                ("datos", "Tablero en /datos/"), ("enlace_externo", "Enlace externo")]

    informe = models.ForeignKey(InformeSemanal, on_delete=models.CASCADE, related_name="eventos")
    tipo = models.CharField(max_length=24, choices=TIPOS)
    fecha_hora = models.DateTimeField(auto_now_add=True)
    origen = models.CharField(max_length=20, choices=ORIGENES, default="enlace_externo")

    class Meta:
        verbose_name = "evento de novedades"
        verbose_name_plural = "eventos de novedades"
        ordering = ["-fecha_hora"]
