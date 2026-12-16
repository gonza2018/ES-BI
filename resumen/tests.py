"""Tests del resumen económico diario: páginas, SEO, API de la tarea programada y limpieza del HTML."""
import json
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ResumenDiario, markdown_a_html

TOKEN = "t" * 40
CONTENIDO = """# Economía argentina hoy

**En 30 segundos**
- El riesgo país bajó a 560 puntos básicos.

## Tablero del día
| Indicador | Valor | Fuente |
|---|---|---|
| Dólar mayorista | $1.475,50 | BCRA |

> **Mirada crítica:** el atraso cambiario sigue.
"""


def crear(dias=0, publicado=True, **kw):
    fecha = timezone.localdate() - timedelta(days=dias)
    datos = {"titulo": f"Resumen del {fecha:%d/%m}", "descripcion": "Dólar, riesgo país y agenda.",
             "contenido": CONTENIDO}
    datos.update(kw)
    return ResumenDiario.objects.create(fecha=fecha, publicado=publicado, **datos)


class MarkdownTests(TestCase):
    def test_convierte_tablas_recuadros_y_baja_el_h1(self):
        html = markdown_a_html(CONTENIDO)
        self.assertIn("<table>", html)
        self.assertIn("<blockquote>", html)
        self.assertNotIn("<h1>", html)
        self.assertIn("<h2>Economía argentina hoy</h2>", html)

    def test_lista_pegada_a_un_parrafo(self):
        html = markdown_a_html("**En 30 segundos**\n- uno\n- dos\n\nTexto\n1. a\n2. b")
        self.assertIn("<ul>\n<li>uno</li>\n<li>dos</li>\n</ul>", html)
        self.assertIn("<ol>", html)

    def test_saca_scripts_estilos_y_enlaces_peligrosos(self):
        html = markdown_a_html('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n'
                               '[x](javascript:alert(1)) <span style="color:red">y</span>')
        self.assertNotIn("<script", html)
        self.assertNotIn("onerror", html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("style=", html)

    def test_enlaces_externos_con_rel(self):
        html = markdown_a_html("[BCRA](https://www.bcra.gob.ar/)")
        self.assertIn('href="https://www.bcra.gob.ar/"', html)
        self.assertIn('rel="noopener nofollow"', html)


class PaginasTests(TestCase):
    def test_detalle_con_seo_y_sin_notas(self):
        r_obj = crear(notas_revision="DATO SIN VERIFICAR", version_corta="TEXTO PARA REDES")
        r = self.client.get(r_obj.get_absolute_url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "<h1 class=\"display-6 fw-bold\">" + r_obj.titulo)
        self.assertContains(r, '<meta name="description" content="Dólar, riesgo país y agenda.">')
        self.assertContains(r, f'rel="canonical" href="http://testserver/resumen/{r_obj.fecha:%Y-%m-%d}/"')
        self.assertContains(r, '"@type": "NewsArticle"')
        self.assertContains(r, "<table>")
        self.assertNotContains(r, "DATO SIN VERIFICAR")
        self.assertNotContains(r, "TEXTO PARA REDES")

    def test_json_ld_escapa_cierre_de_script(self):
        r_obj = crear(titulo="Ojo </script><script>alert(1)</script>")
        r = self.client.get(r_obj.get_absolute_url())
        cuerpo = r.content.decode()
        bloque = cuerpo.split('<script type="application/ld+json">', 1)[1].split("</script>", 1)[0]
        self.assertIn("\\u003c/script\\u003e", bloque)
        json.loads(bloque)

    def test_despublicado_futuro_o_fecha_invalida_da_404(self):
        self.assertEqual(self.client.get(crear(publicado=False).get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(crear(dias=-2).get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get("/resumen/2026-13-45/").status_code, 404)
        self.assertEqual(self.client.get("/resumen/hola/").status_code, 404)

    def test_lista_anterior_siguiente_y_hoy(self):
        viejo, medio, nuevo = crear(dias=3), crear(dias=2), crear(dias=1)
        crear(dias=0, publicado=False)
        r = self.client.get(reverse("resumen:lista"))
        self.assertContains(r, viejo.titulo)
        self.assertContains(r, nuevo.titulo)
        r = self.client.get(medio.get_absolute_url())
        self.assertEqual(r.context["anterior"], viejo)
        self.assertEqual(r.context["siguiente"], nuevo)
        self.assertRedirects(self.client.get(reverse("resumen:hoy")), nuevo.get_absolute_url())

    def test_hoy_sin_resumenes_va_a_la_lista(self):
        self.assertRedirects(self.client.get(reverse("resumen:hoy")), reverse("resumen:lista"))

    def test_menu_portada_sitemap_y_robots(self):
        r_obj = crear()
        inicio = self.client.get(reverse("sitio:inicio"))
        self.assertContains(inicio, "RESUMEN DIARIO")
        self.assertContains(inicio, "resumen-portada")
        self.assertContains(self.client.get("/sitemap.xml"), r_obj.get_absolute_url())
        robots = self.client.get("/robots.txt").content.decode()
        self.assertIn("Allow: /resumen/", robots)
        self.assertIn("Disallow: /resumen/api/", robots)

    def test_portada_sin_resumen_no_muestra_franja(self):
        self.assertNotContains(self.client.get(reverse("sitio:inicio")), "resumen-portada")


@override_settings(RESUMEN_TOKEN=TOKEN)
class ApiTests(TestCase):
    url = "/resumen/api/publicar/"

    def enviar(self, datos, token=TOKEN):
        cabeceras = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        return self.client.post(self.url, json.dumps(datos), content_type="application/json", **cabeceras)

    def datos(self, **kw):
        base = {"titulo": "Dólar estable y riesgo país en baja", "descripcion": "Lo clave del día.",
                "contenido": CONTENIDO, "notas_revision": "Brecha s/d", "version_corta": "Hoy: dólar..."}
        base.update(kw)
        return base

    def test_sin_token_o_token_incorrecto(self):
        self.assertEqual(self.enviar(self.datos(), token=None).status_code, 403)
        self.assertEqual(self.enviar(self.datos(), token="x" * 40).status_code, 403)
        self.assertFalse(ResumenDiario.objects.exists())

    @override_settings(RESUMEN_TOKEN="")
    def test_api_apagada_sin_token_configurado(self):
        self.assertEqual(self.enviar(self.datos(), token="").status_code, 403)

    def test_get_no_permitido(self):
        self.assertEqual(self.client.get(self.url, HTTP_AUTHORIZATION=f"Bearer {TOKEN}").status_code, 405)

    def test_crea_el_de_hoy_y_lo_reemplaza(self):
        r = self.enviar(self.datos())
        self.assertEqual(r.status_code, 201, r.content)
        hoy = timezone.localdate()
        self.assertEqual(r.json()["fecha"], hoy.isoformat())
        self.assertTrue(r.json()["url"].endswith(f"/resumen/{hoy.isoformat()}/"))
        r = self.enviar(self.datos(titulo="Corregido"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["creado"])
        resumen = ResumenDiario.objects.get()
        self.assertEqual(resumen.titulo, "Corregido")
        self.assertEqual(resumen.notas_revision, "Brecha s/d")
        self.assertIn("<table>", resumen.contenido_html)

    def test_fecha_explicita_y_borrador(self):
        r = self.enviar(self.datos(fecha="2026-12-14", publicado=False))
        self.assertEqual(r.status_code, 201)
        resumen = ResumenDiario.objects.get()
        self.assertEqual(str(resumen.fecha), "2026-12-14")
        self.assertFalse(resumen.publicado)

    def test_errores_de_datos(self):
        self.assertEqual(self.client.post(self.url, "no json", content_type="application/json",
                                          HTTP_AUTHORIZATION=f"Bearer {TOKEN}").status_code, 400)
        self.assertEqual(self.enviar([1, 2]).status_code, 400)
        self.assertEqual(self.enviar(self.datos(fecha="14/12/2026")).status_code, 400)
        self.assertEqual(self.enviar(self.datos(titulo=5)).status_code, 400)
        r = self.enviar(self.datos(titulo=""))
        self.assertEqual(r.status_code, 400)
        self.assertIn("titulo", r.json()["campos"])
        self.assertFalse(ResumenDiario.objects.exists())

    def test_envio_demasiado_grande(self):
        self.assertEqual(self.enviar(self.datos(contenido="x" * 210_000)).status_code, 413)
