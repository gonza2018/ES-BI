import time
from urllib.parse import quote

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .models import EventoNovedad, InformeSemanal

BOTS = ("bot", "crawler", "spider", "preview", "facebookexternalhit", "whatsapp")
ORIGENES = {"portada", "novedades", "pagina_informe", "datos"}
REDES = {"whatsapp", "facebook"}
VENTANA_DESCARGA = 30 * 60  # no contar dos descargas del mismo informe en 30 minutos (misma sesión)


def _publicado_o_404(slug):
    informe = InformeSemanal.publicados().filter(slug=slug).first()
    if informe is None:
        raise Http404
    return informe


def _es_bot(request):
    agente = request.META.get("HTTP_USER_AGENT", "").lower()
    return any(b in agente for b in BOTS)


def _origen(request):
    o = request.GET.get("desde", "")
    return o if o in ORIGENES else "enlace_externo"


def _registrar(request, informe, tipo):
    if _es_bot(request):
        return False
    EventoNovedad.objects.create(informe=informe, tipo=tipo, origen=_origen(request))
    return True


@require_safe
def lista(request):
    pagina = Paginator(InformeSemanal.publicados(), 12).get_page(request.GET.get("pagina"))
    return render(request, "novedades/lista.html", {"pagina": pagina})


@require_safe
def detalle(request, slug):
    informe = _publicado_o_404(slug)
    _registrar(request, informe, "vista_pagina")
    url = request.build_absolute_uri(informe.get_absolute_url())
    return render(request, "novedades/detalle.html", {"informe": informe, "url_absoluta": url,
                                                      "MOSTRAR_CONTADOR": settings.MOSTRAR_CONTADOR_NOVEDADES})


@require_safe
def descargar(request, slug):
    informe = _publicado_o_404(slug)
    if not informe.archivo or not informe.archivo.storage.exists(informe.archivo.name):
        raise Http404
    contar = not _es_bot(request)
    # La sesión se usa solo si ya existe (no se crea una cookie nueva para esto).
    if contar and request.session.session_key:
        clave = f"novedades:descarga:{informe.pk}"
        ahora = time.time()
        if ahora - request.session.get(clave, 0) < VENTANA_DESCARGA:
            contar = False
        else:
            request.session[clave] = ahora
    if contar:
        _registrar(request, informe, "descarga")
        InformeSemanal.objects.filter(pk=informe.pk).update(descargas=F("descargas") + 1)
    respuesta = FileResponse(informe.archivo.open("rb"), as_attachment=True, filename=informe.nombre_descarga,
                             content_type="application/pdf")
    respuesta["Cache-Control"] = "no-store"
    return respuesta


@require_safe
def miniatura(request, slug):
    informe = _publicado_o_404(slug)
    if not informe.miniatura or not informe.miniatura.storage.exists(informe.miniatura.name):
        raise Http404
    respuesta = FileResponse(informe.miniatura.open("rb"), content_type="image/png")
    respuesta["Cache-Control"] = "public, max-age=3600"
    return respuesta


@require_safe
def compartir(request, slug, red):
    informe = _publicado_o_404(slug)
    if red not in REDES:
        raise Http404
    _registrar(request, informe, f"compartir_{red}")
    url = request.build_absolute_uri(informe.get_absolute_url())
    if red == "whatsapp":
        destino = "https://wa.me/?text=" + quote(f"{informe.titulo} {url}")
    else:
        destino = "https://www.facebook.com/sharer/sharer.php?u=" + quote(url, safe="")
    return HttpResponseRedirect(destino)
