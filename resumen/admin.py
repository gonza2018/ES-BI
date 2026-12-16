from django.contrib import admin
from django.utils.html import format_html

from .models import ResumenDiario, SerieIndicador


@admin.register(ResumenDiario)
class ResumenDiarioAdmin(admin.ModelAdmin):
    list_display = ("fecha", "titulo", "publicado", "con_notas", "ver")
    list_filter = ("publicado",)
    search_fields = ("titulo", "descripcion", "contenido")
    date_hierarchy = "fecha"
    ordering = ("-fecha",)
    readonly_fields = ("ver", "creado", "actualizado")
    fieldsets = (
        (None, {"fields": ("fecha", "titulo", "descripcion", "contenido")}),
        ("Para vos (no se publica)", {"fields": ("notas_revision", "version_corta")}),
        ("Publicación", {"fields": ("publicado", "ver")}),
        ("Registro", {"classes": ("collapse",), "fields": ("creado", "actualizado")}),
    )
    actions = ["publicar", "despublicar"]

    @admin.display(description="notas", boolean=True)
    def con_notas(self, obj):
        return bool(obj.notas_revision.strip())

    @admin.display(description="en el sitio")
    def ver(self, obj):
        if not obj.pk:
            return "—"
        url = obj.get_absolute_url()
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', url, url)

    @admin.action(description="Publicar")
    def publicar(self, request, queryset):
        queryset.update(publicado=True)

    @admin.action(description="Despublicar")
    def despublicar(self, request, queryset):
        queryset.update(publicado=False)


@admin.register(SerieIndicador)
class SerieIndicadorAdmin(admin.ModelAdmin):
    list_display = ("slug", "cantidad", "ultimo", "actualizado")
    readonly_fields = ("actualizado",)

    @admin.display(description="puntos")
    def cantidad(self, obj):
        return len(obj.datos or [])
