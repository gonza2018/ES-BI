"""Tests del cuadro y los gráficos de indicadores (resumen/indicadores.py) y de su API."""
import json
from datetime import date

from django.test import TestCase, override_settings

from . import indicadores as ind
from .models import ResumenDiario, SerieIndicador
from .servicio_indicadores import actualizar_todo, guardar

TOKEN = "t" * 40


class CalculosTests(TestCase):
    def test_dato_al_asumir_es_el_ultimo_anterior_al_10_12_2023(self):
        puntos = [["2023-12-07", 364.4], ["2023-12-11", 366.0], ["2023-12-13", 800.0]]
        self.assertEqual(ind.dato_al_asumir(puntos), ["2023-12-07", 364.4])

    def test_ultimo_parecido_busca_antes_de_milei(self):
        puntos = [["2018-07-31", 31.2], ["2019-01-31", 49.3], ["2023-11-30", 160.9], ["2026-04-30", 32.0],
                  ["2026-11-30", 31.9]]
        self.assertEqual(ind.ultimo_parecido(puntos, ("rel", 0.03)), ["2018-07-31", 31.2])

    def test_ultimo_parecido_absoluto_y_sin_antecedentes(self):
        self.assertEqual(ind.ultimo_parecido([["2020-05-31", 1.5], ["2026-11-30", 1.5]], ("abs", 0.1)),
                         ["2020-05-31", 1.5])
        self.assertIsNone(ind.ultimo_parecido([["2020-05-31", 3.0], ["2026-11-30", 1.5]], ("abs", 0.1)))

    def test_dolar_a_precios_de_hoy(self):
        inflacion = [["2026-01-31", 10.0], ["2026-02-28", 10.0]]
        reales = ind.a_precios_de_hoy([["2026-01-15", 100.0], ["2026-02-15", 110.0]], inflacion)
        self.assertAlmostEqual(reales[0][1], 110.0)
        self.assertAlmostEqual(reales[1][1], 110.0)

    def test_fechas_de_periodo_de_datos_gob(self):
        self.assertEqual(ind.fecha_de_periodo("2026-04-01", "trimestre"), date(2026, 6, 30))
        self.assertEqual(ind.fecha_de_periodo("2026-07-01", "semestre"), date(2026, 6, 30))
        self.assertEqual(ind.fecha_de_periodo("2002-07-01", "onda"), date(2002, 10, 31))
        self.assertEqual(ind.fecha_de_periodo("2026-02-01", "mes"), date(2026, 2, 28))
        self.assertEqual(ind.formatear_fecha("2026-06-30", "trimestral"), "2T-2026")
        self.assertEqual(ind.formatear_fecha("2026-06-30", "semestral"), "1S-2026")

    def test_fila_del_cuadro(self):
        fila = ind.fila_cuadro("riesgo-pais", [["2019-06-10", 950.0], ["2023-12-07", 1920.0], ["2026-12-15", 947.0]])
        self.assertEqual(fila["actual"], "947 pb")
        self.assertEqual(fila["milei"]["valor"], "1.920 pb")
        self.assertEqual(fila["milei"]["cambio"], "-50,7%")
        self.assertEqual(fila["milei"]["clase"], "tendencia-buena")
        self.assertEqual(fila["parecido"], "10/06/2019")
        fila = ind.fila_cuadro("inflacion-mensual", [["2023-11-30", 12.8], ["2026-11-30", 1.5]])
        self.assertEqual(fila["milei"]["cambio"], "-11,3 p.p.")

    def test_dato_anterior_y_hace_un_anio_con_colores(self):
        puntos = [["2025-06-30", 7.6], ["2026-03-31", 7.8], ["2026-06-30", 7.9]]
        fila = ind.fila_cuadro("desempleo", puntos)
        self.assertEqual(fila["anterior"]["valor"], "7,8%")
        self.assertEqual(fila["anterior"]["flecha"], "▲")
        self.assertEqual(fila["anterior"]["clase"], "tendencia-mala")
        self.assertEqual(fila["hace_un_anio"]["fecha"], "2T-2025")
        self.assertEqual(fila["hace_un_anio"]["cambio"], "+0,3 p.p.")
        salario = ind.fila_cuadro("salario-cbt", [["2025-08-31", 1.30], ["2026-07-31", 1.20], ["2026-08-31", 1.25]])
        self.assertEqual(salario["anterior"]["clase"], "tendencia-buena")
        self.assertEqual(salario["hace_un_anio"]["clase"], "tendencia-mala")
        dolar = ind.fila_cuadro("dolar-oficial", [["2026-12-14", 1629.0], ["2026-12-15", 1625.0]])
        self.assertEqual(dolar["anterior"]["clase"], "tendencia-neutra")
        self.assertIsNone(dolar["hace_un_anio"])

    def test_hace_un_anio_en_series_diarias_toma_el_ultimo_habil(self):
        puntos = [["2025-12-12", 1450.0], ["2025-12-16", 1460.0], ["2026-12-15", 1625.0]]
        self.assertEqual(ind.punto_hace_un_anio(puntos), ["2025-12-12", 1450.0])
        self.assertEqual(ind.punto_hace_un_anio([["2024-02-29", 1.0], ["2025-02-28", 2.0]]), ["2024-02-29", 1.0])

    def test_record_sin_antecedentes(self):
        fila = ind.fila_cuadro("deuda-bruta", [["2019-01-31", 335661.3], ["2023-11-30", 425555.9],
                                               ["2026-10-31", 489634.2]])
        self.assertIn("Más alto que cualquier dato anterior a Milei", fila["parecido"])
        self.assertEqual(fila["actual"], "USD 489.634 M")

    def test_grafico_svg_sin_scripts_ni_estilos(self):
        svg = ind.grafico_svg([["2019-01-31", 10.0], ["2023-11-30", 12.0], ["2026-11-30", 1.5]], "Inflación <x>")
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("Asume Milei", svg)
        self.assertIn("Inflación &lt;x&gt;", svg)
        self.assertNotIn("<script", svg)
        self.assertNotIn("style=", svg)
        self.assertEqual(ind.grafico_svg([["2026-11-30", 1.5]], "x"), "")


def respuestas_falsas(url):
    if "api.bcra.gob.ar" in url:
        id_variable = int(url.split("/monetarias/")[1].split("?")[0])
        detalle = {
            5: [{"fecha": "2023-12-07", "valor": 364.4}, {"fecha": "2026-12-15", "valor": 1627.98}],
            27: [{"fecha": "2023-11-30", "valor": 12.8}, {"fecha": "2026-11-30", "valor": 1.5}],
            28: [{"fecha": "2023-11-30", "valor": 160.9}, {"fecha": "2026-11-30", "valor": 31.9}],
        }[id_variable]
        return {"metadata": {"resultset": {"count": len(detalle)}}, "results": [{"detalle": detalle}]}
    if "argentinadatos" in url:
        return [{"fecha": "2023-12-07", "valor": 1920}, {"fecha": "2026-12-15", "valor": 947}]
    if "datos.gob.ar" in url:
        if "158.1_REPTE" in url:
            return {"data": [["2023-11-01", 460000.0, 400000.0], ["2026-08-01", 1915878.76, 1605497.35]]}
        if "42.3_EPH" in url:
            return {"data": [["2023-07-01", 0.057], ["2026-04-01", 0.079]]}
        return {"data": [["2002-07-01", 0.575, None], ["2023-07-01", None, 0.401], ["2026-07-01", None, 0.323]]}
    raise AssertionError(url)


class ServicioTests(TestCase):
    def test_actualizar_todo_y_panel(self):
        resultado = actualizar_todo(bajar=respuestas_falsas)
        self.assertEqual(resultado["cargadas_iniciales"], ["deuda-bruta"])
        self.assertTrue(all(r["ok"] for r in resultado["series"].values()), resultado)
        pobreza = SerieIndicador.objects.get(slug="pobreza").datos
        self.assertEqual(pobreza[0], ["2002-10-31", 57.49999999999999])
        self.assertEqual(pobreza[-1][0], "2026-06-30")
        salario = SerieIndicador.objects.get(slug="salario-cbt").datos
        self.assertEqual(salario[0], ["2023-11-30", 1.15])
        panel = ind.panel()
        self.assertEqual([f["slug"] for f in panel["filas"]], ind.ORDEN_CUADRO)
        self.assertEqual(len(panel["graficos"]), len(ind.GRAFICOS))

    def test_una_fuente_caida_no_frena_a_las_demas(self):
        def con_falla(url):
            if "argentinadatos" in url:
                raise OSError("sin conexión")
            return respuestas_falsas(url)
        resultado = actualizar_todo(bajar=con_falla)
        self.assertFalse(resultado["series"]["riesgo-pais"]["ok"])
        self.assertTrue(resultado["series"]["dolar-oficial"]["ok"])

    def test_guardar_suma_puntos_sin_repetir_fechas(self):
        guardar("deuda-bruta", [["2026-09-30", 1.0], ["2026-10-31", 2.0]])
        guardar("deuda-bruta", [["2026-10-31", 3.0], ["2026-11-30", 4.0]])
        self.assertEqual(SerieIndicador.objects.get(slug="deuda-bruta").datos,
                         [["2026-09-30", 1.0], ["2026-10-31", 3.0], ["2026-11-30", 4.0]])
        with self.assertRaises(ValueError):
            guardar("cualquiera", [])
        with self.assertRaises(ValueError):
            guardar("deuda-bruta", [["2026-13-01", 1.0]])


class PaginasConIndicadoresTests(TestCase):
    def test_sin_series_no_aparece_y_con_series_si(self):
        resumen = ResumenDiario.objects.create(fecha=date(2026, 12, 1), titulo="T", descripcion="D", contenido="x")
        self.assertNotContains(self.client.get(resumen.get_absolute_url()), "Indicadores clave")
        actualizar_todo(bajar=respuestas_falsas)
        r = self.client.get(resumen.get_absolute_url())
        self.assertContains(r, "Indicadores clave")
        self.assertContains(r, "Recibió Milei")
        self.assertContains(r, '<svg class="grafico-indicador"')
        self.assertContains(self.client.get("/resumen/"), "Indicadores clave")


@override_settings(RESUMEN_TOKEN=TOKEN)
class ApiIndicadoresTests(TestCase):
    url = "/resumen/api/indicadores/"

    def enviar(self, datos, token=TOKEN):
        return self.client.post(self.url, json.dumps(datos), content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_sin_token(self):
        self.assertEqual(self.enviar({"actualizar": True}, token="x" * 40).status_code, 403)

    def test_carga_manual_de_la_deuda(self):
        r = self.enviar({"serie": "deuda-bruta", "puntos": [["2026-11-30", 491000.5]]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["puntos"], 1)
        self.assertEqual(self.enviar({"serie": "nada", "puntos": []}).status_code, 400)
        self.assertEqual(self.enviar({"serie": "deuda-bruta", "puntos": [["2026-11-30", "x"]]}).status_code, 400)

    def test_actualizar_baja_las_series(self):
        from unittest import mock
        with mock.patch("resumen.indicadores._bajar_json", side_effect=respuestas_falsas):
            r = self.enviar({"actualizar": True})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["series"]["dolar-oficial"]["ok"])
