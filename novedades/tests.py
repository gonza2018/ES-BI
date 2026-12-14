"""Tests de los informes semanales (O-005 y O-005b): portada, /novedades/, descarga, contador y admin."""
import tempfile
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from datos.tests import BaseDatos
from portal.tests_paquetes import PNG, ClienteQueCierra, archivos_abiertos_en

from .models import EventoNovedad, InformeSemanal

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


class BaseNovedades(TestCase):
    client_class = ClienteQueCierra

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)
        self._override = override_settings(INFORMES_ROOT=self.raiz)
        self._override.enable()

    def tearDown(self):
        abiertos = archivos_abiertos_en(self.raiz)
        self._override.disable()
        self._tmp.cleanup()
        self.assertEqual(abiertos, [], "quedaron archivos abiertos (en Windows no se podrían borrar)")

    def crear(self, dias=0, serie="novedades", publicado=True, titulo=None, **kw):
        fecha = timezone.localdate() - timedelta(days=dias)
        return InformeSemanal.objects.create(
            serie=serie, titulo=titulo or f"Informe {fecha:%d/%m}", fecha=fecha, publicado=publicado,
            resumen="Lo nuevo de la semana.", archivo=SimpleUploadedFile("x.pdf", PDF, "application/pdf"), **kw,
        )


class PortadaTests(BaseNovedades):
    def test_sin_informes_no_aparece_la_seccion(self):
        r = self.client.get(reverse("sitio:inicio"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "novedades-portada")

    def test_muestra_el_mas_nuevo_y_tres_anteriores_en_orden(self):
        for d in (21, 0, 14, 7, 28):
            self.crear(dias=d, titulo=f"Hace {d} días")
        r = self.client.get(reverse("sitio:inicio"))
        html = r.content.decode()
        self.assertContains(r, "novedades-portada")
        posiciones = [html.index(f"Hace {d} días") for d in (0, 7, 14, 21)]
        self.assertEqual(posiciones, sorted(posiciones))
        self.assertNotIn("Hace 28 días", html)  # solo 1 + 3
        self.assertContains(r, "?desde=portada")

    def test_despublicado_no_aparece(self):
        self.crear(publicado=False, titulo="Oculto")
        self.assertNotContains(self.client.get(reverse("sitio:inicio")), "Oculto")

    def test_pastilla_nuevo_solo_hasta_7_dias(self):
        self.assertTrue(self.crear(dias=7).es_nuevo())
        self.assertFalse(self.crear(dias=8).es_nuevo())


class DescargaTests(BaseNovedades):
    def test_descarga_sirve_el_pdf_y_cuenta(self):
        i = self.crear(dias=0, serie="fragilidad")
        r = self.client.get(reverse("novedades:descargar", args=[i.slug]) + "?desde=portada")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.contenido, PDF)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn(f"Fragilidad_financiera_{i.fecha:%Y-%m-%d}.pdf", r["Content-Disposition"])
        i.refresh_from_db()
        self.assertEqual(i.descargas, 1)
        ev = EventoNovedad.objects.get()
        self.assertEqual((ev.tipo, ev.origen), ("descarga", "portada"))

    def test_despublicado_da_404(self):
        i = self.crear(publicado=False)
        self.assertEqual(self.client.get(reverse("novedades:descargar", args=[i.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse("novedades:detalle", args=[i.slug])).status_code, 404)

    def test_bots_no_cuentan(self):
        i = self.crear()
        r = self.client.get(reverse("novedades:descargar", args=[i.slug]), HTTP_USER_AGENT="WhatsApp/2.23")
        self.assertEqual(r.status_code, 200)
        i.refresh_from_db()
        self.assertEqual(i.descargas, 0)
        self.assertFalse(EventoNovedad.objects.exists())

    def test_misma_sesion_no_cuenta_dos_veces_en_30_minutos(self):
        i = self.crear()
        s = self.client.session
        s["x"] = 1
        s.save()
        url = reverse("novedades:descargar", args=[i.slug])
        self.client.get(url)
        self.client.get(url)
        i.refresh_from_db()
        self.assertEqual(i.descargas, 1)

    def test_sin_sesion_previa_no_crea_cookie(self):
        i = self.crear()
        r = self.client.get(reverse("novedades:descargar", args=[i.slug]))
        self.assertNotIn("sessionid", r.cookies)

    def test_origen_desconocido_es_enlace_externo(self):
        i = self.crear()
        self.client.get(reverse("novedades:descargar", args=[i.slug]) + "?desde=cualquiera")
        self.assertEqual(EventoNovedad.objects.get().origen, "enlace_externo")


class PaginasTests(BaseNovedades):
    def test_lista_ordenada_y_paginada(self):
        for d in range(14):
            self.crear(dias=d * 7, titulo=f"Semana {d:02d}")
        r = self.client.get(reverse("novedades:lista"))
        html = r.content.decode()
        self.assertLess(html.index("Semana 00"), html.index("Semana 01"))
        self.assertNotIn("Semana 12", html)
        self.assertContains(self.client.get(reverse("novedades:lista") + "?pagina=2"), "Semana 12")

    def test_detalle_registra_vista_y_tiene_open_graph(self):
        i = self.crear(miniatura=SimpleUploadedFile("m.png", PNG, "image/png"))
        r = self.client.get(reverse("novedades:detalle", args=[i.slug]))
        self.assertContains(r, 'property="og:image"')
        self.assertContains(r, reverse("novedades:miniatura", args=[i.slug]))
        self.assertEqual(EventoNovedad.objects.get().tipo, "vista_pagina")
        self.assertNotContains(r, "0 descargas")  # el contador no se muestra al público
        m = self.client.get(reverse("novedades:miniatura", args=[i.slug]))
        self.assertEqual((m.status_code, m["Content-Type"]), (200, "image/png"))

    @override_settings(MOSTRAR_CONTADOR_NOVEDADES=True)
    def test_contador_visible_si_se_activa(self):
        i = self.crear()
        self.assertContains(self.client.get(reverse("novedades:detalle", args=[i.slug])), "0 descargas")

    def test_compartir_registra_y_redirige(self):
        i = self.crear()
        r = self.client.get(reverse("novedades:compartir", args=[i.slug, "whatsapp"]) + "?desde=portada")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("https://wa.me/?text="))
        r = self.client.get(reverse("novedades:compartir", args=[i.slug, "facebook"]))
        self.assertTrue(r["Location"].startswith("https://www.facebook.com/sharer/"))
        self.assertEqual(EventoNovedad.objects.filter(tipo__startswith="compartir").count(), 2)
        self.assertEqual(self.client.get(reverse("novedades:compartir", args=[i.slug, "x"])).status_code, 404)

    def test_sitemap_y_robots(self):
        visible = self.crear(titulo="Visible")
        oculto = self.crear(dias=1, publicado=False, titulo="Oculto")
        r = self.client.get("/sitemap.xml")
        self.assertContains(r, reverse("novedades:lista"))
        self.assertContains(r, visible.get_absolute_url())
        self.assertNotContains(r, oculto.get_absolute_url())
        self.assertContains(self.client.get("/robots.txt"), "Allow: /novedades/")

    def test_pie_enlaza_novedades(self):
        self.assertContains(self.client.get(reverse("sitio:inicio")), reverse("novedades:lista"))

    def test_slug_unico_por_serie_y_fecha(self):
        a, b = self.crear(serie="fragilidad"), self.crear(serie="fragilidad")
        self.assertNotEqual(a.slug, b.slug)
        self.assertTrue(b.slug.startswith(a.slug))


class AdminTests(BaseNovedades):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_superuser("yo@gserelic.com", "clave-segura-123")
        self.client.force_login(self.admin)

    def _alta(self, archivo):
        return self.client.post(reverse("admin:novedades_informesemanal_add"), {
            "serie": "fragilidad", "titulo": "Fragilidad financiera: semana del 7 al 11 de diciembre de 2026",
            "fecha": "14/12/2026", "periodo_cubierto": "", "resumen": "", "publicado": "on", "archivo": archivo,
        })

    def test_pdf_invalido_se_rechaza(self):
        r = self._alta(SimpleUploadedFile("trucho.pdf", b"<html>no</html>", "application/pdf"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no es un PDF")
        self.assertFalse(InformeSemanal.objects.exists())

    def test_pdf_valido_se_guarda_en_el_disco_de_datos(self):
        r = self._alta(SimpleUploadedFile("informe.pdf", PDF, "application/pdf"))
        self.assertEqual(r.status_code, 302, r.content[:2000])
        i = InformeSemanal.objects.get()
        self.assertEqual(i.slug, "fragilidad-2026-12-14")
        self.assertTrue((self.raiz / "fragilidad" / "2026" / "Fragilidad_financiera_2026-12-14.pdf").is_file())

    def test_lista_del_admin_muestra_contadores(self):
        self.crear()
        r = self.client.get(reverse("admin:novedades_informesemanal_changelist"))
        self.assertContains(r, "compartidos")


class VisorDatosTests(BaseDatos):
    """El tablero de /datos/ muestra «Descargar informe» cuando tiene un informe publicado relacionado."""

    def setUp(self):
        super().setUp()
        self._tmp_inf = tempfile.TemporaryDirectory()
        self._ov_inf = override_settings(INFORMES_ROOT=Path(self._tmp_inf.name))
        self._ov_inf.enable()

    def tearDown(self):
        self._ov_inf.disable()
        self._tmp_inf.cleanup()
        super().tearDown()

    def test_boton_descargar_informe(self):
        paquete = self.subir_datos()
        url = reverse("datos:visor", args=[paquete.slug])
        self.assertNotContains(self.client.get(url), "Descargar informe")
        InformeSemanal.objects.create(serie="fragilidad", titulo="Fragilidad", paquete=paquete,
                                      archivo=SimpleUploadedFile("x.pdf", PDF, "application/pdf"))
        r = self.client.get(url)
        self.assertContains(r, "Descargar informe")
        self.assertContains(r, "?desde=datos")
