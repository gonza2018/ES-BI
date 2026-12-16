import hmac
import json
from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_safe

from . import indicadores
from .models import ResumenDiario
from .servicio_indicadores import actualizar_todo, guardar

CAMPOS_API = ("titulo", "descripcion", "contenido", "version_corta", "notas_revision")
MAX_CUERPO_API = 200 * 1024


@require_safe
def lista(request):
    pagina = Paginator(ResumenDiario.publicados(), 20).get_page(request.GET.get("pagina"))
    return render(request, "resumen/lista.html", {"pagina": pagina, "panel": indicadores.panel()})


@require_safe
def hoy(request):
    """/resumen/hoy/: siempre lleva al último resumen publicado (dirección fácil de compartir)."""
    ultimo = ResumenDiario.publicados().first()
    if ultimo is None:
        return redirect("resumen:lista")
    return redirect(ultimo)


@require_safe
def detalle(request, fecha):
    try:
        dia = date.fromisoformat(fecha)
    except ValueError:
        raise Http404
    resumen = ResumenDiario.publicados().filter(fecha=dia).first()
    if resumen is None:
        raise Http404
    publicados = ResumenDiario.publicados()
    return render(request, "resumen/detalle.html", {
        "resumen": resumen,
        "datos_estructurados": _datos_estructurados(request, resumen),
        "panel": indicadores.panel(),
        "anterior": publicados.filter(fecha__lt=dia).first(),
        "siguiente": publicados.filter(fecha__gt=dia).order_by("fecha").first(),
    })


def _url_base(request):
    if settings.HOST_CANONICO:
        return f"https://{settings.HOST_CANONICO}"
    return request.build_absolute_uri("/").rstrip("/")


def _datos_estructurados(request, resumen):
    """JSON-LD de tipo NewsArticle para Google, escapado para ir dentro de <script>."""
    base = _url_base(request)
    autor = {"@type": "Person", "name": settings.FIRMA_NOMBRE, "url": f"{base}/cv/"}
    datos = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": resumen.titulo,
        "description": resumen.descripcion,
        "datePublished": resumen.creado.isoformat(),
        "dateModified": resumen.actualizado.isoformat(),
        "inLanguage": "es-AR",
        "mainEntityOfPage": f"{base}{resumen.get_absolute_url()}",
        "image": [f"{base}{static('sitio/img/og_es_bi.jpg')}"],
        "author": [autor],
        "publisher": {"@type": "Organization", "name": "ES & BI", "url": f"{base}/",
                      "logo": {"@type": "ImageObject", "url": f"{base}{static('sitio/img/es_bi_logo.png')}"}},
    }
    texto = json.dumps(datos, ensure_ascii=False)
    return texto.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _token_valido(request):
    token = settings.RESUMEN_TOKEN
    enviado = request.headers.get("Authorization", "")
    return bool(token) and len(token) >= 32 and hmac.compare_digest(enviado, f"Bearer {token}")


@csrf_exempt
@never_cache
@require_POST
def publicar(request):
    """API de la tarea programada. POST JSON con `Authorization: Bearer <RESUMEN_TOKEN>`.

    Campos: fecha (AAAA-MM-DD, opcional: hoy), titulo, descripcion, contenido (Markdown),
    version_corta, notas_revision, publicado (opcional: true). Si ya hay un resumen de esa fecha,
    lo reemplaza (así se puede corregir volviendo a enviar).
    """
    if not _token_valido(request):
        return JsonResponse({"error": "No autorizado."}, status=403)
    if len(request.body) > MAX_CUERPO_API:
        return JsonResponse({"error": "El envío pesa más de 200 KB."}, status=413)
    try:
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise ValueError
    except ValueError:
        return JsonResponse({"error": "El cuerpo tiene que ser un objeto JSON."}, status=400)

    try:
        fecha = date.fromisoformat(datos["fecha"]) if datos.get("fecha") else timezone.localdate()
    except (TypeError, ValueError):
        return JsonResponse({"error": "fecha: usar el formato AAAA-MM-DD."}, status=400)

    resumen = ResumenDiario.objects.filter(fecha=fecha).first()
    creado = resumen is None
    resumen = resumen or ResumenDiario(fecha=fecha)
    for campo in CAMPOS_API:
        if campo in datos:
            if not isinstance(datos[campo], str):
                return JsonResponse({"error": f"{campo}: tiene que ser texto."}, status=400)
            setattr(resumen, campo, datos[campo].strip())
    if "publicado" in datos:
        resumen.publicado = bool(datos["publicado"])
    try:
        resumen.full_clean()
    except ValidationError as e:
        return JsonResponse({"error": "Datos inválidos.", "campos": e.message_dict}, status=400)
    resumen.save()
    return JsonResponse({
        "ok": True,
        "creado": creado,
        "fecha": resumen.fecha.isoformat(),
        "publicado": resumen.publicado,
        "palabras": resumen.palabras(),
        "url": request.build_absolute_uri(resumen.get_absolute_url()),
    }, status=201 if creado else 200)


def _leer_json(request):
    if len(request.body) > MAX_CUERPO_API:
        return None, JsonResponse({"error": "El envío pesa más de 200 KB."}, status=413)
    try:
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise ValueError
    except ValueError:
        return None, JsonResponse({"error": "El cuerpo tiene que ser un objeto JSON."}, status=400)
    return datos, None


@csrf_exempt
@never_cache
@require_POST
def api_indicadores(request):
    """Series del cuadro de indicadores. POST JSON con `Authorization: Bearer <RESUMEN_TOKEN>`.

    {"actualizar": true}: baja del BCRA y de ArgentinaDatos el dólar, la inflación y el riesgo país.
    {"serie": "deuda-bruta", "puntos": [["2026-11-30", 491000.5]], "reemplazar": false}: carga datos a mano.
    """
    if not _token_valido(request):
        return JsonResponse({"error": "No autorizado."}, status=403)
    datos, error = _leer_json(request)
    if error:
        return error
    if datos.get("actualizar"):
        return JsonResponse({"ok": True, **actualizar_todo()})
    try:
        total = guardar(str(datos.get("serie", "")), datos.get("puntos") or [], bool(datos.get("reemplazar")))
    except (TypeError, ValueError) as e:
        return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse({"ok": True, "serie": datos["serie"], "puntos": total})
