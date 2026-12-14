"""Lectura de un CSV exportado desde el Administrador de anuncios de Meta.

Sirve para usar la herramienta sin token de API. Exporta el informe a nivel de
campaña, con una sola ventana de fechas (sin desglose por día).

Los nombres de columna cambian según el idioma y la moneda de la cuenta, así que
se reconocen por alias. Si tu exportación usa otro nombre, pásalo con las
opciones --col-* de la línea de comandos.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Optional

from ..modelos import DatosPeriodo, Metricas, Periodo, total_campanas

# Cada campo acepta varios encabezados. Los que terminan en "*" se comparan por prefijo
# (ej. "Importe gastado (USD)").
ALIAS = {
    "nombre": ["nombre de la campana", "campaign name"],
    "gasto": ["importe gastado*", "amount spent*"],
    "impresiones": ["impresiones", "impressions"],
    "alcance": ["alcance", "reach"],
    "clics": ["clics en el enlace", "link clicks"],
    "resultados": ["resultados", "results"],
    "inicio": ["inicio del informe", "reporting starts"],
    "fin": ["fin del informe", "reporting ends"],
}
OBLIGATORIOS = ("nombre", "gasto", "impresiones")


class ErrorCsv(ValueError):
    pass


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def numero(valor: Optional[str]) -> float:
    """Convierte números de exportaciones en distintos formatos regionales.

    "1234.5", "1,234.50", "1.234,50", "1234,5" y "" (vacío = 0).
    """
    if valor is None:
        return 0.0
    v = str(valor).strip().replace(" ", "").replace(" ", "")
    v = re.sub(r"[^\d,.\-]", "", v)
    if v in ("", "-"):
        return 0.0
    if "," in v and "." in v:
        if v.rfind(",") > v.rfind("."):
            v = v.replace(".", "").replace(",", ".")
        else:
            v = v.replace(",", "")
    elif "," in v:
        partes = v.split(",")
        if len(partes) > 2 or (len(partes) == 2 and len(partes[1]) == 3):
            v = v.replace(",", "")  # separador de miles
        else:
            v = v.replace(",", ".")  # coma decimal
    return float(v)


def _buscar_columna(encabezados: list[str], candidatos: list[str]) -> Optional[str]:
    norm = {normalizar(h): h for h in encabezados}
    for c in candidatos:
        c = normalizar(c)
        if c.endswith("*"):
            pref = c[:-1]
            for n, original in norm.items():
                if n.startswith(pref):
                    return original
        elif c in norm:
            return norm[c]
    return None


def _fecha(valor: str) -> Optional[date]:
    valor = (valor or "").strip()
    for patron in (r"(\d{4})-(\d{2})-(\d{2})", r"(\d{2})/(\d{2})/(\d{4})"):
        m = re.fullmatch(patron, valor)
        if m:
            g = m.groups()
            if len(g[0]) == 4:
                return date(int(g[0]), int(g[1]), int(g[2]))
            return date(int(g[2]), int(g[1]), int(g[0]))
    return None


def leer_csv(
    ruta: str | Path,
    periodo: Optional[Periodo] = None,
    columnas: Optional[dict[str, str]] = None,
    alcance_cuenta: Optional[int] = None,
    moneda: Optional[str] = None,
) -> DatosPeriodo:
    """Lee un CSV de campañas.

    periodo: si no se pasa, se toma de las columnas de inicio y fin del informe.
    columnas: nombres de columna personalizados, ej. {"resultados": "Clientes potenciales"}.
    alcance_cuenta: alcance deduplicado de la cuenta (fila de total en Ads Manager),
        porque sumar el alcance de las campañas lo infla.
    """
    ruta = Path(ruta)
    texto = ruta.read_text(encoding="utf-8-sig")
    try:
        dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    lector = csv.DictReader(texto.splitlines(), dialect=dialecto)
    encabezados = lector.fieldnames or []

    cols: dict[str, Optional[str]] = {}
    for campo, alias in ALIAS.items():
        if columnas and columnas.get(campo):
            if columnas[campo] not in encabezados:
                raise ErrorCsv(
                    f"La columna '{columnas[campo]}' no está en {ruta.name}. "
                    f"Columnas disponibles: {', '.join(encabezados)}"
                )
            cols[campo] = columnas[campo]
        else:
            cols[campo] = _buscar_columna(encabezados, alias)

    faltan = [c for c in OBLIGATORIOS if not cols[c]]
    if faltan:
        raise ErrorCsv(
            f"No encontré las columnas {', '.join(faltan)} en {ruta.name}. "
            f"Columnas disponibles: {', '.join(encabezados)}. "
            "Usa --col-nombre, --col-gasto, etc. para indicarlas."
        )

    if moneda is None and cols["gasto"]:
        m = re.search(r"\(([A-Z]{3})\)", cols["gasto"])
        moneda = m.group(1) if m else "USD"

    campanas: list[Metricas] = []
    fechas_ini: set[date] = set()
    fechas_fin: set[date] = set()
    for fila in lector:
        nombre = (fila.get(cols["nombre"]) or "").strip()
        if not nombre:
            continue  # filas de total o vacías
        alcance = fila.get(cols["alcance"]) if cols["alcance"] else None
        campanas.append(
            Metricas(
                nombre=nombre,
                gasto=numero(fila.get(cols["gasto"])),
                impresiones=int(numero(fila.get(cols["impresiones"]))),
                alcance=int(numero(alcance)) if alcance not in (None, "") else None,
                clics=int(numero(fila.get(cols["clics"]))) if cols["clics"] else 0,
                resultados=numero(fila.get(cols["resultados"])) if cols["resultados"] else 0.0,
            )
        )
        if cols["inicio"] and (f := _fecha(fila.get(cols["inicio"], ""))):
            fechas_ini.add(f)
        if cols["fin"] and (f := _fecha(fila.get(cols["fin"], ""))):
            fechas_fin.add(f)

    if not campanas:
        raise ErrorCsv(f"{ruta.name} no tiene filas de campañas.")

    if periodo is None:
        if len(fechas_ini) == 1 and len(fechas_fin) == 1:
            periodo = Periodo(fechas_ini.pop(), fechas_fin.pop())
        elif len(fechas_ini) > 1 or len(fechas_fin) > 1:
            raise ErrorCsv(
                f"{ruta.name} tiene varias ventanas de fechas (¿desglose por día?). "
                "Exporta una sola ventana sin desglose por tiempo."
            )
        else:
            raise ErrorCsv(
                f"{ruta.name} no trae columnas de fecha. Indica el periodo con --desde y --hasta."
            )

    cuenta = total_campanas(campanas, "Cuenta")
    # Con una sola campaña, su alcance es el de la cuenta.
    if alcance_cuenta is None and len(campanas) == 1:
        alcance_cuenta = campanas[0].alcance
    cuenta.alcance = alcance_cuenta
    return DatosPeriodo(periodo=periodo, cuenta=cuenta, campanas=campanas, moneda=moneda or "USD")
