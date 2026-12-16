"""Indicadores clave del resumen diario: series, cuadro comparativo y gráficos SVG.

Series (se guardan en la base, modelo SerieIndicador):
- dolar-oficial: tipo de cambio mayorista de referencia (Com. A 3500), BCRA, diaria.
- inflacion-mensual / inflacion-interanual: IPC, BCRA (dato INDEC), mensual.
- riesgo-pais: EMBI Argentina (JP Morgan), vía ArgentinaDatos, diaria.
- deuda-bruta: deuda bruta de la Administración Central, Secretaría de Finanzas, mensual. Esta no se
  baja sola (el sitio oficial no responde fuera de la Argentina): se carga por la API o el admin.

Para cada indicador el cuadro muestra el último dato, el que «recibió» el gobierno de Milei (último dato
anterior al 10/12/2023) y la fecha del último valor parecido. El dólar se compara en términos reales
(a precios de hoy, deflactado por el IPC), porque en pesos corrientes siempre es un récord.
"""
import calendar
import json
import math
import urllib.request
from bisect import bisect_right
from datetime import date, timedelta

from django.utils import timezone

INICIO_MILEI = date(2023, 12, 10)
DESDE_GRAFICO = date(2019, 1, 1)
USER_AGENT = "gserelic.com (resumen diario)"

BCRA_URL = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/{id}?desde={desde}&limit=3000&offset={offset}"
DATOSGOB_URL = "https://apis.datos.gob.ar/series/api/series/?ids={ids}&limit=5000&format=json"
RIESGO_URL = "https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais"

# Cómo se buscan los valores parecidos: ("rel", 0.03) = ±3%; ("abs", 0.1) = ±0,1 puntos.
SERIES = {
    "dolar-oficial": {
        "mejor": None,
        "nombre": "Dólar oficial mayorista", "unidad": "$ por USD", "decimales": 2, "prefijo": "$",
        "fuente": "BCRA (Com. A 3500)", "frecuencia": "diaria", "bcra": 5, "desde": "2002-03-01",
        "parecido": ("rel", 0.03), "real": True,
    },
    "inflacion-mensual": {
        "mejor": 'baja',
        "nombre": "Inflación mensual", "unidad": "%", "decimales": 1, "sufijo": "%",
        "fuente": "INDEC vía BCRA", "frecuencia": "mensual", "bcra": 27, "desde": "1943-01-01",
        "parecido": ("abs", 0.1),
    },
    "inflacion-interanual": {
        "mejor": 'baja',
        "nombre": "Inflación interanual", "unidad": "%", "decimales": 1, "sufijo": "%",
        "fuente": "INDEC vía BCRA", "frecuencia": "mensual", "bcra": 28, "desde": "1944-01-01",
        "parecido": ("rel", 0.03),
    },
    "deuda-bruta": {
        "mejor": 'baja',
        "nombre": "Deuda bruta en dólares", "unidad": "millones de USD", "decimales": 0, "prefijo": "USD ",
        "sufijo": " M", "fuente": "Secretaría de Finanzas", "frecuencia": "mensual",
        "parecido": ("rel", 0.01),
    },
    "desempleo": {
        "mejor": 'baja',
        "nombre": "Tasa de desempleo", "unidad": "%", "decimales": 1, "sufijo": "%",
        "fuente": "INDEC, EPH (31 aglomerados)", "frecuencia": "trimestral",
        "datosgob": [("42.3_EPH_PUNTUATAL_0_M_30", "trimestre", 100)], "parecido": ("abs", 0.2),
    },
    "salario-cbt": {
        "mejor": 'sube',
        "nombre": "Salario promedio en canastas básicas", "unidad": "canastas básicas totales", "decimales": 2,
        "sufijo": " CBT", "fuente": "RIPTE (Sec. de Trabajo) / CBT por adulto equivalente (INDEC)",
        "frecuencia": "mensual", "cociente": ("158.1_REPTE_0_0_5", "150.1_LA_POBREZA_0_D_13"),
        "parecido": ("rel", 0.03),
    },
    "pobreza": {
        "mejor": 'baja',
        "nombre": "Pobreza (personas)", "unidad": "% de personas", "decimales": 1, "sufijo": "%",
        "fuente": "INDEC, EPH (31 aglomerados)", "frecuencia": "semestral",
        "datosgob": [("64.1_T_0_0_5", "onda", 100), ("64.2_POBLACION_NUA_0_0_34_74", "semestre", 100)],
        "parecido": ("abs", 0.5),
    },
    "riesgo-pais": {
        "mejor": 'baja',
        "nombre": "Riesgo país", "unidad": "puntos básicos", "decimales": 0, "sufijo": " pb",
        "fuente": "JP Morgan vía ArgentinaDatos", "frecuencia": "diaria", "argentinadatos": True,
        "parecido": ("rel", 0.03),
    },
}

ORDEN_CUADRO = ["dolar-oficial", "inflacion-mensual", "inflacion-interanual", "deuda-bruta", "riesgo-pais",
                "desempleo", "salario-cbt", "pobreza"]
GRAFICOS = [
    ("dolar-oficial", "Dólar oficial mayorista ($ por USD)"),
    ("inflacion-mensual", "Inflación mensual (%)"),
    ("deuda-bruta", "Deuda bruta de la Administración Central (millones de USD)"),
    ("riesgo-pais", "Riesgo país (puntos básicos)"),
    ("desempleo", "Tasa de desempleo (%)"),
    ("salario-cbt", "Salario promedio en canastas básicas totales"),
    ("pobreza", "Pobreza de personas (%)"),
]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# ---------------------------------------------------------------- descarga

def _bajar_json(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=30) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def bajar_bcra(id_variable, desde, bajar=_bajar_json):
    puntos, offset = [], 0
    while True:
        datos = bajar(BCRA_URL.format(id=id_variable, desde=desde, offset=offset))
        detalle = datos["results"][0]["detalle"] if datos.get("results") else []
        puntos += [[d["fecha"], float(d["valor"])] for d in detalle if d.get("valor") is not None]
        total = datos.get("metadata", {}).get("resultset", {}).get("count", 0)
        offset += len(detalle)
        if not detalle or offset >= total:
            return sorted(puntos)


def bajar_riesgo_pais(bajar=_bajar_json):
    return sorted([d["fecha"], float(d["valor"])] for d in bajar(RIESGO_URL) if d.get("valor") is not None)


def _fin_de_mes(anio, mes):
    return date(anio, mes, calendar.monthrange(anio, mes)[1])


def fecha_de_periodo(texto, tipo):
    """Fecha de cierre del período de un dato de datos.gob.ar (la API usa marcas distintas según la serie)."""
    f = date.fromisoformat(texto[:10])
    if tipo == "mes":
        return _fin_de_mes(f.year, f.month)
    if tipo == "trimestre":  # marca = primer día del trimestre
        return _fin_de_mes(f.year, f.month + 2)
    if tipo == "semestre":  # marca = día siguiente al cierre del semestre
        return date.fromordinal(f.toordinal() - 1)
    if tipo == "onda":  # EPH puntual: enero = onda de mayo, julio = onda de octubre
        return _fin_de_mes(f.year, 5 if f.month <= 6 else 10)
    raise ValueError(tipo)


def bajar_datosgob(ids, bajar=_bajar_json):
    """{id: [[fecha_iso_original, valor], ...]} de la API de series de datos.gob.ar."""
    datos = bajar(DATOSGOB_URL.format(ids=",".join(ids)))
    salida = {i: [] for i in ids}
    for fila in datos.get("data", []):
        for i, valor in zip(ids, fila[1:]):
            if valor is not None:
                salida[i].append([fila[0], float(valor)])
    return salida


def bajar_serie(slug, bajar=None):
    bajar = bajar or _bajar_json
    conf = SERIES[slug]
    if conf.get("datosgob"):
        ids = [i for i, _, _ in conf["datosgob"]]
        crudos = bajar_datosgob(ids, bajar)
        puntos = {}
        for i, tipo, factor in conf["datosgob"]:
            for fecha, valor in crudos[i]:
                puntos[fecha_de_periodo(fecha, tipo).isoformat()] = valor * factor
        return sorted([f, v] for f, v in puntos.items())
    if conf.get("cociente"):
        numerador, denominador = conf["cociente"]
        crudos = bajar_datosgob([numerador, denominador], bajar)
        divisor = dict(crudos[denominador])
        return sorted([fecha_de_periodo(f, "mes").isoformat(), v / divisor[f]]
                      for f, v in crudos[numerador] if divisor.get(f))
    if conf.get("bcra"):
        return bajar_bcra(conf["bcra"], conf["desde"], bajar)
    if conf.get("argentinadatos"):
        return bajar_riesgo_pais(bajar)
    raise ValueError(f"{slug}: se carga a mano (API o admin).")


def normalizar_puntos(puntos):
    """[[fecha, valor], ...] → lista ordenada, sin fechas repetidas (gana la última). Error si algo no sirve."""
    limpios = {}
    for punto in puntos:
        if not isinstance(punto, (list, tuple)) or len(punto) != 2:
            raise ValueError("Cada punto tiene que ser [\"AAAA-MM-DD\", valor].")
        fecha, valor = punto
        date.fromisoformat(str(fecha))
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise ValueError(f"{fecha}: el valor tiene que ser un número.")
        limpios[str(fecha)] = float(valor)
    return [[f, v] for f, v in sorted(limpios.items())]


# ---------------------------------------------------------------- cálculos

def _fecha(texto):
    return date.fromisoformat(texto)


def indice_de_precios(inflacion_mensual):
    """Nivel de precios por mes (AAAA-MM) a partir de la inflación mensual: [(mes, nivel)] ordenado."""
    nivel, salida = 1.0, []
    for fecha, valor in inflacion_mensual:
        nivel *= 1 + valor / 100
        salida.append((fecha[:7], nivel))
    return salida


def a_precios_de_hoy(puntos, inflacion_mensual):
    """Lleva una serie en pesos a precios del último mes con IPC publicado."""
    indice = indice_de_precios(inflacion_mensual)
    if not indice:
        return puntos
    meses = [m for m, _ in indice]
    ultimo = indice[-1][1]
    salida = []
    for fecha, valor in puntos:
        i = bisect_right(meses, fecha[:7]) - 1
        if i < 0:
            continue
        salida.append([fecha, valor * ultimo / indice[i][1]])
    return salida


def _parecido(a, b, criterio):
    tipo, tolerancia = criterio
    if tipo == "abs":
        return abs(a - b) <= tolerancia + 1e-9
    return abs(a - b) <= tolerancia * abs(b)


def ultimo_parecido(puntos, criterio, antes_de=INICIO_MILEI):
    """Último dato anterior a `antes_de` (por defecto, el 10/12/2023) con un valor parecido al actual.

    Responde «a qué momento histórico se parece el valor de hoy». None = no hubo ninguno.
    """
    if not puntos:
        return None
    actual = puntos[-1][1]
    for fecha, valor in reversed(puntos):
        if _fecha(fecha) < antes_de and _parecido(valor, actual, criterio):
            return [fecha, valor]
    return None


def dato_al_asumir(puntos):
    anteriores = [p for p in puntos if _fecha(p[0]) < INICIO_MILEI]
    return anteriores[-1] if anteriores else None


def formatear(valor, conf, con_unidad=True):
    if valor is None:
        return "s/d"
    texto = f"{valor:,.{conf['decimales']}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if not con_unidad:
        return texto
    return f"{conf.get('prefijo', '')}{texto}{conf.get('sufijo', '')}"


def formatear_fecha(texto, frecuencia):
    f = _fecha(texto)
    if frecuencia == "trimestral":
        return f"{(f.month - 1) // 3 + 1}T-{f.year}"
    if frecuencia == "semestral":
        return f"{1 if f.month <= 6 else 2}S-{f.year}"
    if frecuencia == "mensual":
        return f"{MESES[f.month - 1]}-{f.year}"
    return f.strftime("%d/%m/%Y")


def variacion(actual, base, conf):
    if base is None or base == 0:
        return "s/d"
    if conf.get("sufijo") == "%":
        diferencia = actual - base
        return f"{'+' if diferencia >= 0 else ''}{formatear(diferencia, conf, False)} p.p."
    cambio = (actual / base - 1) * 100
    return f"{'+' if cambio >= 0 else ''}{cambio:,.1f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def punto_hace_un_anio(puntos):
    """Dato del mismo período del año anterior (o el último disponible hasta esa fecha, con 10 días de margen)."""
    actual = _fecha(puntos[-1][0])
    try:
        objetivo = actual.replace(year=actual.year - 1)
    except ValueError:  # 29 de febrero
        objetivo = actual.replace(year=actual.year - 1, day=28)
    if objetivo.month != actual.month or (actual + timedelta(days=1)).month != actual.month:
        objetivo = date(objetivo.year, objetivo.month, calendar.monthrange(objetivo.year, objetivo.month)[1])
    candidatos = [p for p in puntos if _fecha(p[0]) <= objetivo]
    if not candidatos or (objetivo - _fecha(candidatos[-1][0])).days > 10:
        return None
    return candidatos[-1]


def comparar(actual, base, conf):
    """Celda de comparación: valor y fecha de la base, variación, flecha y si el cambio es bueno o malo."""
    if not base:
        return None
    diferencia = actual[1] - base[1]
    if abs(diferencia) < 1e-9:
        flecha, clase = "=", "tendencia-neutra"
    else:
        flecha = "▲" if diferencia > 0 else "▼"
        mejor = conf.get("mejor")
        if mejor is None:
            clase = "tendencia-neutra"
        else:
            buena = (diferencia > 0) == (mejor == "sube")
            clase = "tendencia-buena" if buena else "tendencia-mala"
    return {
        "valor": formatear(base[1], conf),
        "fecha": formatear_fecha(base[0], conf["frecuencia"]),
        "cambio": variacion(actual[1], base[1], conf),
        "flecha": flecha,
        "clase": clase,
    }


def fila_cuadro(slug, puntos, inflacion_mensual=None):
    conf = SERIES[slug]
    if not puntos:
        return {"slug": slug, "nombre": conf["nombre"], "fuente": conf["fuente"], "sin_datos": True}
    actual = puntos[-1]
    al_asumir = dato_al_asumir(puntos)
    comparables = a_precios_de_hoy(puntos, inflacion_mensual) if conf.get("real") and inflacion_mensual else puntos
    parecido = ultimo_parecido(comparables, conf["parecido"])
    if parecido:
        texto_parecido = formatear_fecha(parecido[0], conf["frecuencia"])
        if conf.get("real") and inflacion_mensual:
            texto_parecido += f" (en términos reales: {formatear(parecido[1], conf)} de hoy)"
    else:
        previos = [v for f, v in comparables if _fecha(f) < INICIO_MILEI]
        desde = _fecha(comparables[0][0]).year if comparables else ""
        if previos and comparables[-1][1] > max(previos):
            texto_parecido = f"Más alto que cualquier dato anterior a Milei (serie desde {desde})"
        elif previos and comparables[-1][1] < min(previos):
            texto_parecido = f"Más bajo que cualquier dato anterior a Milei (serie desde {desde})"
        else:
            texto_parecido = f"Sin un valor parecido antes de Milei (serie desde {desde})"
    return {
        "slug": slug,
        "nombre": conf["nombre"],
        "fuente": conf["fuente"],
        "actual": formatear(actual[1], conf),
        "fecha_actual": formatear_fecha(actual[0], conf["frecuencia"]),
        "anterior": comparar(actual, puntos[-2] if len(puntos) > 1 else None, conf),
        "hace_un_anio": comparar(actual, punto_hace_un_anio(puntos), conf),
        "milei": comparar(actual, al_asumir, conf),
        "parecido": texto_parecido,
    }


# ---------------------------------------------------------------- gráficos

ANCHO, ALTO = 640, 300
MARGEN = {"izq": 78, "der": 14, "arr": 16, "abj": 34}
COLOR_LINEA = "#0d6efd"
COLOR_EJE = "#6c757d"
COLOR_GRILLA = "#dee2e6"
COLOR_MILEI = "#dc3545"


def _reducir(puntos, maximo=400):
    if len(puntos) <= maximo:
        return puntos
    paso = len(puntos) / maximo
    elegidos = [puntos[int(i * paso)] for i in range(maximo)]
    return elegidos + [puntos[-1]] if elegidos[-1] != puntos[-1] else elegidos


def _escala(minimo, maximo, marcas=5):
    """Marcas «redondas» del eje vertical (1, 2, 2,5 o 5 por potencia de 10)."""
    if maximo <= minimo:
        maximo = minimo + 1
    bruto = (maximo - minimo) / (marcas - 1)
    potencia = 10 ** math.floor(math.log10(bruto))
    paso = next(m * potencia for m in (1, 2, 2.5, 5, 10) if m * potencia >= bruto)
    inicio = math.floor(minimo / paso) * paso
    fin = math.ceil(maximo / paso) * paso
    return [inicio + i * paso for i in range(round((fin - inicio) / paso) + 1)]


def _texto_eje(valor):
    if abs(valor) >= 1000:
        return f"{valor:,.0f}".replace(",", ".")
    if valor == int(valor):
        return f"{int(valor)}"
    return f"{valor:.1f}".replace(".", ",")


def grafico_svg(puntos, titulo, desde=DESDE_GRAFICO):
    """Gráfico de línea en SVG (sin JavaScript ni estilos inline: cumple la CSP del sitio)."""
    from django.utils.html import escape

    puntos = [p for p in puntos if _fecha(p[0]) >= desde]
    if len(puntos) < 2:
        return ""
    puntos = _reducir(puntos)
    x0, x1 = _fecha(puntos[0][0]).toordinal(), _fecha(puntos[-1][0]).toordinal()
    valores = [v for _, v in puntos]
    piso = 0 if 0 <= min(valores) < max(valores) / 2 else min(valores)
    marcas = _escala(piso, max(valores))
    y0, y1 = marcas[0], marcas[-1]
    ancho_util = ANCHO - MARGEN["izq"] - MARGEN["der"]
    alto_util = ALTO - MARGEN["arr"] - MARGEN["abj"]

    def px(fecha_ord):
        return MARGEN["izq"] + (fecha_ord - x0) / max(x1 - x0, 1) * ancho_util

    def py(valor):
        return MARGEN["arr"] + (1 - (valor - y0) / max(y1 - y0, 1e-9)) * alto_util

    partes = [
        f'<svg class="grafico-indicador" viewBox="0 0 {ANCHO} {ALTO}" role="img" aria-label="{escape(titulo)}" '
        f'xmlns="http://www.w3.org/2000/svg" font-family="system-ui, sans-serif" font-size="17">',
        f"<title>{escape(titulo)}</title>",
    ]
    for v in marcas:
        y = py(v)
        partes.append(f'<line x1="{MARGEN["izq"]}" x2="{ANCHO - MARGEN["der"]}" y1="{y:.1f}" y2="{y:.1f}" stroke="{COLOR_GRILLA}"/>')
        partes.append(f'<text x="{MARGEN["izq"] - 8}" y="{y + 6:.1f}" text-anchor="end" fill="{COLOR_EJE}">{_texto_eje(v)}</text>')
    anio_ini, anio_fin = _fecha(puntos[0][0]).year, _fecha(puntos[-1][0]).year
    for anio in range(anio_ini, anio_fin + 1):
        o = date(anio, 1, 1).toordinal()
        if x0 <= o <= x1:
            x = px(o)
            partes.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{MARGEN["arr"]}" y2="{ALTO - MARGEN["abj"]}" stroke="{COLOR_GRILLA}"/>')
            partes.append(f'<text x="{x + 3:.1f}" y="{ALTO - MARGEN["abj"] + 22}" fill="{COLOR_EJE}">{anio}</text>')
    om = INICIO_MILEI.toordinal()
    if x0 <= om <= x1:
        x = px(om)
        partes.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{MARGEN["arr"]}" y2="{ALTO - MARGEN["abj"]}" '
                      f'stroke="{COLOR_MILEI}" stroke-dasharray="4 3"/>')
        partes.append(f'<text x="{x - 4:.1f}" y="{MARGEN["arr"] + 14}" text-anchor="end" fill="{COLOR_MILEI}">Asume Milei</text>')
    trazo = " ".join(f"{'M' if i == 0 else 'L'}{px(_fecha(f).toordinal()):.1f},{py(v):.1f}" for i, (f, v) in enumerate(puntos))
    partes.append(f'<path d="{trazo}" fill="none" stroke="{COLOR_LINEA}" stroke-width="2.5" stroke-linejoin="round"/>')
    ultimo = puntos[-1]
    partes.append(f'<circle cx="{px(_fecha(ultimo[0]).toordinal()):.1f}" cy="{py(ultimo[1]):.1f}" r="5" fill="{COLOR_LINEA}"/>')
    partes.append("</svg>")
    return "".join(partes)


# ---------------------------------------------------------------- armado para la plantilla

def panel(series=None):
    """Datos para la plantilla: filas del cuadro y gráficos. `series` = {slug: puntos} (por defecto, la base)."""
    if series is None:
        from .models import SerieIndicador
        series = {s.slug: s.datos for s in SerieIndicador.objects.all()}
    if not any(series.values()):
        return None
    inflacion = series.get("inflacion-mensual") or []
    filas = [fila_cuadro(slug, series.get(slug) or [], inflacion) for slug in ORDEN_CUADRO]
    graficos = []
    for slug, titulo in GRAFICOS:
        svg = grafico_svg(series.get(slug) or [], titulo)
        if svg:
            graficos.append({"slug": slug, "titulo": titulo, "svg": svg, "fuente": SERIES[slug]["fuente"]})
    return {"filas": filas, "graficos": graficos, "hoy": timezone.localdate()}
