from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import EventoNovedad, InformeSemanal


@admin.register(InformeSemanal)
class InformeSemanalAdmin(admin.ModelAdmin):
    list_display = ("titulo", "serie", "fecha", "publicado", "descargas", "vistas", "compartidos", "ver")
    list_filter = ("serie", "publicado")
    search_fields = ("titulo", "resumen", "periodo_cubierto")
    date_hierarchy = "fecha"
    ordering = ("-fecha",)
    readonly_fields = ("slug", "descargas", "vistas", "compartidos", "ver", "creado", "actualizado")
    fieldsets = (
        (None, {"fields": ("serie", "titulo", "fecha", "periodo_cubierto", "resumen")}),
        ("Archivos", {"fields": ("archivo", "miniatura")}),
        ("Publicación", {"fields": ("publicado", "paquete", "slug", "ver")}),
        ("Contador", {"fields": ("descargas", "vistas", "compartidos")}),
        ("Registro", {"classes": ("collapse",), "fields": ("creado", "actualizado")}),
    )
    actions = ["publicar", "despublicar"]

    @admin.display(description="vistas")
    def vistas(self, obj):
        return obj.contar("vista_pagina") if obj.pk else 0

    @admin.display(description="compartidos")
    def compartidos(self, obj):
        return obj.eventos.filter(tipo__startswith="compartir").count() if obj.pk else 0

    @admin.display(description="en el sitio")
    def ver(self, obj):
        if not obj.pk or not obj.slug:
            return "—"
        url = reverse("novedades:detalle", args=[obj.slug])
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', url, url)

    @admin.action(description="Publicar")
    def publicar(self, request, queryset):
        queryset.update(publicado=True)

    @admin.action(description="Despublicar")
    def despublicar(self, request, queryset):
        queryset.update(publicado=False)


@admin.register(EventoNovedad)
class EventoNovedadAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "informe", "tipo", "origen")
    list_filter = ("tipo", "origen", "informe__serie")
    date_hierarchy = "fecha_hora"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
