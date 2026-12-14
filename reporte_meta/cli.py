"""Línea de comandos.

Ejemplos:
  reporte-meta api --cuenta 1234567890 --desde 2026-11-01 --hasta 2026-11-30 --cliente "Clínica Sol"
  reporte-meta csv noviembre.csv --anterior octubre.csv --cliente "Clínica Sol"
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from . import __version__
from .fuentes import api, csv_meta
from .html import generar_html
from .presentacion import generar_presentacion, leer_contenido
from .modelos import Periodo

# Atajos para los tipos de resultado más comunes en la API.
TIPOS_RESULTADO = {
    "leads": ("lead", "Clientes potenciales"),
    "mensajes": ("onsite_conversion.messaging_conversation_started_7d", "Conversaciones iniciadas"),
    "compras": ("purchase", "Compras"),
    "registros": ("complete_registration", "Registros"),
    "clics": ("link_click", "Clics en el enlace"),
}


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Fecha inválida '{texto}'. Usa el formato AAAA-MM-DD.")


def _mes(texto: str, hoy: Optional[date] = None) -> Periodo:
    """'2026-11' o 'anterior' (el último mes completo)."""
    if texto == "anterior":
        hoy = hoy or date.today()
        return Periodo(hoy.replace(day=1), hoy).mes_anterior()
    try:
        anio, mes = (int(x) for x in texto.split("-"))
        return Periodo.mes(anio, mes)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Mes inválido '{texto}'. Usa AAAA-MM o 'anterior'.")


def _periodos(args) -> tuple[Optional[Periodo], Optional[Periodo]]:
    if args.mes:
        if args.desde or args.hasta:
            sys.exit("Error: usa --mes o --desde/--hasta, no ambos.")
        actual = args.mes
    else:
        actual = Periodo(args.desde, args.hasta) if args.desde and args.hasta else None
    if (args.desde is None) != (args.hasta is None):
        sys.exit("Error: usa --desde y --hasta juntos.")
    if args.mes and not (getattr(args, "comparar_desde", None) or getattr(args, "comparar_hasta", None)):
        return actual, actual.mes_anterior()
    if getattr(args, "comparar_desde", None) or getattr(args, "comparar_hasta", None):
        if not (args.comparar_desde and args.comparar_hasta):
            sys.exit("Error: usa --comparar-desde y --comparar-hasta juntos.")
        anterior = Periodo(args.comparar_desde, args.comparar_hasta)
    else:
        anterior = actual.anterior() if actual else None
    return actual, anterior


def _comunes(p: argparse.ArgumentParser) -> None:
    p.add_argument("--cliente", required=True, help="Nombre del cliente que aparece en el reporte.")
    p.add_argument("--agencia", default="", help="Nombre de tu agencia (aparece arriba).")
    p.add_argument("--nombre-resultado", help="Cómo se llaman los resultados en el reporte.")
    p.add_argument(
        "--estilo",
        choices=["reporte", "presentacion"],
        default="reporte",
        help="'reporte' (una página) o 'presentacion' (diapositivas 16:9 para enviar como PDF).",
    )
    p.add_argument("--color", default="#D41F2F", help="Color de acento para el estilo presentación (hex).")
    p.add_argument("--logo", type=Path, help="Logo (PNG o SVG) para el estilo presentación.")
    p.add_argument(
        "--cambios",
        choices=["todos", "principal", "ninguno"],
        default="todos",
        help="Estilo presentación: mostrar la variación en todas las cifras, solo en los resultados, o en ninguna.",
    )
    p.add_argument(
        "--sin-lectura",
        action="store_true",
        help="Estilo presentación: quitar la página automática 'Lo que nos dicen los datos'.",
    )
    p.add_argument(
        "--contenido",
        help="Archivo de texto con diapositivas extra (estilo presentación). "
        "Puede llevar {mes}, que se reemplaza por AAAA-MM del periodo, ej. contenido/cliente-{mes}.md",
    )
    p.add_argument("--salida", "-o", type=Path, help="Archivo HTML de salida, o carpeta donde guardarlo.")
    p.add_argument("--desde", type=_fecha, help="Inicio del periodo (AAAA-MM-DD).")
    p.add_argument("--hasta", type=_fecha, help="Fin del periodo (AAAA-MM-DD).")
    p.add_argument(
        "--mes",
        type=_mes,
        help="Mes calendario (AAAA-MM) o 'anterior' para el último mes completo. "
        "Se compara con el mes calendario previo.",
    )


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reporte-meta",
        description="Genera reportes HTML de Meta Ads en español, comparando periodos.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="fuente", required=True)

    pa = sub.add_parser("api", help="Leer los datos desde la Marketing API de Meta.")
    pa.add_argument("--cuenta", required=True, help="ID de la cuenta publicitaria (con o sin act_).")
    pa.add_argument(
        "--resultado",
        default="leads",
        help=f"Qué contar como resultado: {', '.join(TIPOS_RESULTADO)} "
        "o cualquier action_type de Meta. Por defecto: leads.",
    )
    pa.add_argument("--comparar-desde", type=_fecha, help="Inicio del periodo a comparar.")
    pa.add_argument("--comparar-hasta", type=_fecha, help="Fin del periodo a comparar.")
    pa.add_argument("--sin-comparar", action="store_true", help="No comparar con otro periodo.")
    pa.add_argument("--version-api", default=api.VERSION_API_POR_DEFECTO)
    _comunes(pa)

    pc = sub.add_parser("csv", help="Leer un CSV exportado del Administrador de anuncios.")
    pc.add_argument("archivo", type=Path, help="CSV del periodo actual.")
    pc.add_argument("--anterior", type=Path, help="CSV del periodo a comparar.")
    pc.add_argument("--alcance", type=int, help="Alcance total de la cuenta en el periodo actual.")
    pc.add_argument("--alcance-anterior", type=int, help="Alcance total en el periodo anterior.")
    pc.add_argument("--moneda", help="Código de moneda (USD, COP...). Se detecta del CSV si es posible.")
    for campo in csv_meta.ALIAS:
        pc.add_argument(f"--col-{campo}", help=f"Nombre de la columna de {campo} en tu CSV.")
    _comunes(pc)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = construir_parser().parse_args(argv)
    actual_p, anterior_p = _periodos(args)

    try:
        if args.fuente == "api":
            token = os.environ.get("META_ACCESS_TOKEN") or _token_de_env(Path(".env"))
            if not token:
                sys.exit(
                    "Error: define META_ACCESS_TOKEN como variable de entorno o en un archivo .env "
                    "en la carpeta desde donde ejecutas el comando.\n"
                    "Más info en el README, sección 'Conseguir el token'."
                )
            if actual_p is None:
                sys.exit("Error: con la API necesitas --mes, o --desde y --hasta.")
            tipo, nombre_def = TIPOS_RESULTADO.get(args.resultado, (args.resultado, "Resultados"))
            nombre_res = args.nombre_resultado or nombre_def
            actual = api.leer_periodo(args.cuenta, token, actual_p, tipo, args.version_api)
            anterior = (
                None if args.sin_comparar
                else api.leer_periodo(args.cuenta, token, anterior_p, tipo, args.version_api)
            )
        else:
            columnas = {c: getattr(args, f"col_{c}") for c in csv_meta.ALIAS if getattr(args, f"col_{c}")}
            nombre_res = args.nombre_resultado or "Resultados"
            actual = csv_meta.leer_csv(args.archivo, actual_p, columnas, args.alcance, args.moneda)
            anterior = None
            if args.anterior:
                # Si el usuario dio fechas, el CSV anterior usa la ventana anterior calculada;
                # si no, se leen del propio archivo.
                anterior = csv_meta.leer_csv(
                    args.anterior,
                    anterior_p if actual_p else None,
                    columnas,
                    args.alcance_anterior,
                    args.moneda or actual.moneda,
                )
                if anterior.periodo.dias != actual.periodo.dias and not args.mes:
                    print(
                        f"Aviso: los periodos no tienen la misma duración "
                        f"({actual.periodo.dias} vs {anterior.periodo.dias} días). "
                        "Las variaciones pueden ser engañosas.",
                        file=sys.stderr,
                    )
    except (api.ErrorApiMeta, csv_meta.ErrorCsv, ValueError) as e:
        sys.exit(f"Error: {e}")

    nombre = f"reporte-{_slug(args.cliente)}-{actual.periodo.desde:%Y%m%d}-{actual.periodo.hasta:%Y%m%d}.html"
    salida = args.salida or Path(nombre)
    if salida.is_dir():
        salida = salida / nombre
    if args.estilo == "presentacion":
        if args.logo and not args.logo.is_file():
            sys.exit(f"Error: no encontré el logo en {args.logo}")
        extra = None
        if args.contenido:
            ruta = Path(args.contenido.replace("{mes}", f"{actual.periodo.desde:%Y-%m}"))
            if not ruta.is_file():
                print(f"Aviso: no encontré {ruta}; el informe sale solo con la parte de pauta.", file=sys.stderr)
            else:
                extra = leer_contenido(ruta.read_text(encoding="utf-8"))
                if not extra:
                    print(f"Aviso: {ruta} no tiene contenido; el informe sale solo con la parte de pauta.",
                          file=sys.stderr)
                else:
                    print(f"Contenido agregado desde {ruta}: {len(extra)} diapositiva(s).")
        contenido = generar_presentacion(
            actual, anterior, args.cliente, nombre_res, args.agencia, args.color, args.logo,
            contenido=extra, cambios=args.cambios, lectura=not args.sin_lectura,
        )
    else:
        contenido = generar_html(actual, anterior, args.cliente, nombre_res, args.agencia)
    salida.write_text(contenido, encoding="utf-8")
    print(f"Reporte creado: {salida.resolve()}")
    return 0


def _token_de_env(ruta: Path) -> Optional[str]:
    """Lee META_ACCESS_TOKEN de un archivo .env sencillo (CLAVE=valor)."""
    if not ruta.is_file():
        return None
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        clave, _, valor = linea.strip().partition("=")
        if clave.strip() == "META_ACCESS_TOKEN" and valor.strip():
            return valor.strip().strip("'\"")
    return None


def _slug(texto: str) -> str:
    norm = csv_meta.normalizar(texto)
    slug = "".join(ch if ch.isalnum() else "-" for ch in norm)
    return "-".join(parte for parte in slug.split("-") if parte) or "cliente"


if __name__ == "__main__":
    raise SystemExit(main())
