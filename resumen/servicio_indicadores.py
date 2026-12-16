"""Actualización de las series de indicadores (la usan la API y el comando actualizar_indicadores)."""
import json
from pathlib import Path

from .indicadores import SERIES, bajar_serie, normalizar_puntos
from .models import SerieIndicador

DATOS_INICIALES = Path(__file__).resolve().parent / "datos"


def guardar(slug, puntos, reemplazar=False):
    """Agrega (o reemplaza) puntos de una serie. Devuelve la cantidad total de puntos."""
    if slug not in SERIES:
        raise ValueError(f"Indicador desconocido: {slug}.")
    puntos = normalizar_puntos(puntos)
    serie, _ = SerieIndicador.objects.get_or_create(slug=slug)
    if reemplazar:
        serie.datos = puntos
    else:
        serie.datos = normalizar_puntos((serie.datos or []) + puntos)
    serie.save()
    return len(serie.datos)


def cargar_iniciales():
    """Carga las series que vienen con el sitio (hoy, la deuda bruta 2019-2026) si todavía no están."""
    cargadas = []
    for archivo in sorted(DATOS_INICIALES.glob("*.json")):
        slug = archivo.stem
        if not SerieIndicador.objects.filter(slug=slug).exclude(datos=[]).exists():
            guardar(slug, json.loads(archivo.read_text(encoding="utf-8")))
            cargadas.append(slug)
    return cargadas


def actualizar_todo(bajar=None):
    """Baja de internet las series automáticas. Un error en una no frena a las demás."""
    resultado = {"cargadas_iniciales": cargar_iniciales(), "series": {}}
    for slug, conf in SERIES.items():
        if not any(conf.get(k) for k in ("bcra", "argentinadatos", "datosgob", "cociente")):
            continue
        try:
            puntos = bajar_serie(slug, bajar)
            if not puntos:
                raise ValueError("la fuente no devolvió datos")
            total = guardar(slug, puntos, reemplazar=True)
            resultado["series"][slug] = {"ok": True, "puntos": total, "ultimo": puntos[-1]}
        except Exception as e:  # noqa: BLE001 — se informa y se sigue con la próxima
            resultado["series"][slug] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
    return resultado
