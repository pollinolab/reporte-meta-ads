"""Lectura desde la Marketing API de Meta (endpoint /act_<id>/insights).

Documentación: https://developers.facebook.com/docs/marketing-api/insights
Solo usa la librería estándar de Python.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Iterable, Optional

from ..modelos import DatosPeriodo, Metricas, Periodo

VERSION_API_POR_DEFECTO = "v26.0"
CAMPOS = "campaign_name,spend,impressions,reach,inline_link_clicks,actions,account_currency"

# Recibe una URL y devuelve el JSON ya decodificado. Se puede reemplazar en tests.
Descargador = Callable[[str], dict]


class ErrorApiMeta(RuntimeError):
    pass


def _descargar(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", errors="replace")
        try:
            msg = json.loads(cuerpo)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            msg = cuerpo[:300]
        raise ErrorApiMeta(f"Meta respondió {e.code}: {msg}") from None
    except urllib.error.URLError as e:
        raise ErrorApiMeta(f"No se pudo conectar con Meta: {e.reason}") from None


def _filas(
    cuenta_id: str,
    token: str,
    periodo: Periodo,
    nivel: str,
    version: str,
    descargar: Descargador,
) -> Iterable[dict]:
    cuenta_id = cuenta_id if cuenta_id.startswith("act_") else f"act_{cuenta_id}"
    params = {
        "fields": CAMPOS,
        "level": nivel,
        "time_range": json.dumps(
            {"since": periodo.desde.isoformat(), "until": periodo.hasta.isoformat()}
        ),
        "limit": "500",
        "access_token": token,
    }
    url: Optional[str] = (
        f"https://graph.facebook.com/{version}/{cuenta_id}/insights?"
        + urllib.parse.urlencode(params)
    )
    while url:
        datos = descargar(url)
        if "error" in datos:
            raise ErrorApiMeta(datos["error"].get("message", str(datos["error"])))
        yield from datos.get("data", [])
        url = datos.get("paging", {}).get("next")


def contar_acciones(acciones: Optional[list], tipo_resultado: str) -> float:
    """Suma el valor de las acciones del tipo pedido (por ejemplo 'lead')."""
    total = 0.0
    for a in acciones or []:
        if a.get("action_type") == tipo_resultado:
            total += float(a.get("value", 0) or 0)
    return total


def _a_metricas(fila: dict, nombre: str, tipo_resultado: str) -> Metricas:
    alcance = fila.get("reach")
    return Metricas(
        nombre=nombre,
        gasto=float(fila.get("spend", 0) or 0),
        impresiones=int(fila.get("impressions", 0) or 0),
        alcance=int(alcance) if alcance not in (None, "") else None,
        clics=int(fila.get("inline_link_clicks", 0) or 0),
        resultados=contar_acciones(fila.get("actions"), tipo_resultado),
    )


def leer_periodo(
    cuenta_id: str,
    token: str,
    periodo: Periodo,
    tipo_resultado: str,
    version: str = VERSION_API_POR_DEFECTO,
    descargar: Descargador = _descargar,
) -> DatosPeriodo:
    """Dos consultas: nivel cuenta (para el alcance deduplicado real) y nivel campaña."""
    filas_cuenta = list(_filas(cuenta_id, token, periodo, "account", version, descargar))
    filas_campanas = list(_filas(cuenta_id, token, periodo, "campaign", version, descargar))

    moneda = "USD"
    for f in filas_cuenta + filas_campanas:
        if f.get("account_currency"):
            moneda = f["account_currency"]
            break

    if filas_cuenta:
        cuenta = _a_metricas(filas_cuenta[0], "Cuenta", tipo_resultado)
    else:
        # Sin actividad en el periodo: Meta devuelve data vacía.
        cuenta = Metricas(nombre="Cuenta", alcance=0)

    campanas = [
        _a_metricas(f, f.get("campaign_name") or "(sin nombre)", tipo_resultado)
        for f in filas_campanas
    ]
    return DatosPeriodo(periodo=periodo, cuenta=cuenta, campanas=campanas, moneda=moneda)
