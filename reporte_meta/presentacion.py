"""Estilo "presentación": una diapositiva 16:9 por idea, pensado para enviar como PDF.

Se imprime desde el navegador (Archivo > Imprimir > Guardar como PDF) y cada
diapositiva queda en su propia página.
"""

from __future__ import annotations

import base64
import mimetypes
from datetime import date
from html import escape
from pathlib import Path
from typing import Optional

from .html import fmt_dec, fmt_dinero, fmt_entero, fmt_pct, resumen, _miles
from .modelos import DatosPeriodo, Periodo, variacion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
MESES_CORTOS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]


def _rango_corto(d: DatosPeriodo) -> str:
    a, b = d.periodo.desde, d.periodo.hasta
    if a.month == b.month and a.year == b.year:
        return f"{a.day} AL {b.day} {MESES_CORTOS[a.month - 1]}"
    return f"{a.day} {MESES_CORTOS[a.month - 1]} AL {b.day} {MESES_CORTOS[b.month - 1]}"


def _rango_largo(d: DatosPeriodo) -> str:
    a, b = d.periodo.desde, d.periodo.hasta
    if a.month == b.month and a.year == b.year:
        return f"{a.day} al {b.day} de {MESES[a.month - 1]} de {a.year}"
    return f"{a:%d/%m/%Y} al {b:%d/%m/%Y}"


def _titulo_periodo(d: DatosPeriodo) -> str:
    a = d.periodo.desde
    if d.periodo == Periodo.mes(a.year, a.month):
        return f"Resultados de {MESES[a.month - 1]}"
    return "Resultados del periodo"


def _minus(texto: str) -> str:
    return texto[:1].lower() + texto[1:]


def _cambio(actual: Optional[float], anterior: Optional[float], sube_bueno: Optional[bool]) -> str:
    """Texto corto entre paréntesis, como (+37,1%). Vacío si no hay base."""
    v = variacion(actual, anterior)
    if v is None:
        return ""
    signo = "+" if v > 0 else "−" if v < 0 else ""
    clase = ""
    if sube_bueno is not None and abs(v) >= 0.05:
        clase = "bien" if (v > 0) == sube_bueno else "mal"
    return f' <span class="cambio {clase}">({signo}{_miles(abs(v), 1)}%)</span>'


def _logo_html(logo: Optional[Path], agencia: str, clase: str) -> str:
    if logo and logo.is_file():
        tipo = mimetypes.guess_type(logo.name)[0] or "image/png"
        datos = base64.b64encode(logo.read_bytes()).decode()
        return f'<img class="{clase}" src="data:{tipo};base64,{datos}" alt="{escape(agencia)}">'
    if agencia:
        return f'<div class="{clase} logo-texto">{escape(agencia)}</div>'
    return ""


def _tile(valor: str, texto: str, destacado: bool = False) -> str:
    return (
        f'<div class="tile{" destacado" if destacado else ""}">'
        f'<div class="num">{valor}</div><div class="txt">{texto}</div></div>'
    )


CSS = """
@page{size:13.333in 7.5in;margin:0}
*{box-sizing:border-box}
html,body{margin:0;background:#2a2a2a}
body{font-family:Montserrat,"Helvetica Neue",Arial,sans-serif;color:#f2f2f2;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.slide{width:1334px;height:750px;margin:24px auto;background:#111;position:relative;padding:92px 90px 0;overflow:hidden}
.etiqueta{font-size:19px;letter-spacing:.22em;text-transform:uppercase;color:#a9a9a9;display:flex;align-items:center;gap:14px}
.etiqueta::before{content:"";width:0;height:0;border-left:10px solid transparent;border-right:10px solid transparent;border-bottom:17px solid var(--acento)}
h2{font-size:44px;font-weight:800;margin:14px 0 36px;letter-spacing:-.01em}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:22px}
.tile{background:#1a1a1a;border:1px solid #262626;border-radius:6px;padding:28px 28px 30px;min-height:160px}
.tile.destacado{background:var(--acento);border-color:var(--acento)}
.num{font-size:58px;font-weight:800;line-height:1.05;letter-spacing:-.01em}
.txt{font-size:21px;color:#b5b5b5;margin-top:10px}
.destacado .txt{color:#fff;font-weight:600}
.cambio.bien{color:#4cd38a}.cambio.mal{color:#ff7b7b}
.destacado .cambio{color:#fff}
.pie{position:absolute;left:90px;right:90px;bottom:42px;display:flex;justify-content:space-between;align-items:flex-end;font-size:16px;color:#8a8a8a}
.logo-pie{height:30px}
.logo-texto{font-weight:800;color:#fff;letter-spacing:.04em}
.logo-pie.logo-texto{font-size:24px;height:auto}
.portada{padding-top:90px}
.logo-portada{height:100px}
.logo-portada.logo-texto{font-size:72px;height:auto}
.portada .etiqueta{margin-top:96px}
.portada .etiqueta::before{display:none}
.portada h1{font-size:76px;font-weight:800;line-height:1.02;margin:22px 0 18px;max-width:640px}
.portada .cliente{font-size:32px;font-weight:700;color:var(--acento)}
.portada .fecha{position:absolute;bottom:110px;left:90px;font-size:19px;letter-spacing:.22em;color:#a9a9a9;text-transform:uppercase}
ul.lectura{list-style:none;margin:0;padding:0;display:grid;gap:18px}
ul.lectura li{background:#1a1a1a;border:1px solid #262626;border-left:6px solid var(--acento);border-radius:6px;padding:20px 26px;font-size:23px;line-height:1.4}
@media print{html,body{background:#111}.slide{margin:0;break-after:page}}
"""


def generar_presentacion(
    actual: DatosPeriodo,
    anterior: Optional[DatosPeriodo],
    cliente: str,
    nombre_resultado: str = "Resultados",
    agencia: str = "",
    acento: str = "#D41F2F",
    logo: Optional[Path] = None,
    hoy: Optional[date] = None,
    contenido: Optional[list] = None,
    cambios: str = "todos",
    lectura: bool = True,
) -> str:
    """cambios: 'todos' (variación en cada cifra), 'principal' (solo en los resultados)
    o 'ninguno'. lectura: incluir la página automática "Lo que nos dicen los datos"."""
    hoy = hoy or date.today()
    m, c = actual.moneda, actual.cuenta
    p = anterior.cuenta if anterior else None
    fuente = f"Fuente: Meta Ads Manager, {_rango_largo(actual)}."
    if anterior and cambios != "ninguno":
        fuente += f" Cambios frente al {_rango_largo(anterior)}."
    pie = f'<div class="pie"><span>{escape(fuente)}</span>{_logo_html(logo, agencia, "logo-pie")}</div>'
    etq = f"META ADS | {_rango_corto(actual)}"

    diapositivas = []

    # 1. Portada
    diapositivas.append(
        '<section class="slide portada">'
        f'{_logo_html(logo, agencia, "logo-portada")}'
        '<div class="etiqueta">Informe de resultados</div>'
        f"<h1>{escape(_titulo_periodo(actual))}</h1>"
        f'<div class="cliente">{escape(cliente)}</div>'
        f'<div class="fecha">{MESES[hoy.month - 1]} de {hoy.year}</div>'
        "</section>"
    )

    # 2. La pauta en números
    dias = actual.periodo.dias
    def cambio(a, b, sube_bueno, principal=False):
        if cambios == "ninguno" or (cambios == "principal" and not principal):
            return ""
        return _cambio(a, b, sube_bueno)

    tiles = [
        _tile(fmt_entero(c.resultados), escape(_minus(nombre_resultado))
              + cambio(c.resultados, p.resultados if p else None, True, principal=True), destacado=True),
        _tile(f"{escape(m)} {fmt_dinero(c.gasto, m).lstrip('$')}", f"invertidos en {dias} días"
              + cambio(c.gasto, p.gasto if p else None, None)),
    ]
    if c.alcance is not None:
        tiles.append(_tile(fmt_entero(c.alcance), "personas alcanzadas"
                           + cambio(c.alcance, p.alcance if p else None, True)))
    tiles.append(_tile(fmt_entero(c.impresiones), "impresiones"
                       + cambio(c.impresiones, p.impresiones if p else None, True)))
    diapositivas.append(
        f'<section class="slide"><div class="etiqueta">{etq}</div><h2>La pauta en números</h2>'
        f'<div class="grid">{"".join(tiles[:4])}</div>{pie}</section>'
    )

    # 3. Eficiencia
    def antes(valor: str) -> str:
        return f" (antes {valor})" if anterior and cambios == "todos" else ""

    ef = [
        _tile(fmt_dinero(c.costo_por_resultado, m),
              f"por cada {escape(_minus(_singular(nombre_resultado)))}"
              + antes(fmt_dinero(p.costo_por_resultado, m) if p else ""), destacado=True),
        _tile(fmt_pct(c.ctr), "de quienes vieron el anuncio hicieron clic"
              + antes(fmt_pct(p.ctr) if p else "")),
        _tile(fmt_dinero(c.cpc, m), "costo por clic" + antes(fmt_dinero(p.cpc, m) if p else "")),
    ]
    if c.frecuencia is not None:
        ef.append(_tile(fmt_dec(c.frecuencia), "veces vio el anuncio cada persona, en promedio"
                        + antes(fmt_dec(p.frecuencia) if p else "")))
    else:
        ef.append(_tile(fmt_dinero(c.cpm, m), "costo por mil impresiones"
                        + antes(fmt_dinero(p.cpm, m) if p else "")))
    diapositivas.append(
        f'<section class="slide"><div class="etiqueta">{etq}</div><h2>Cuánto costó cada resultado</h2>'
        f'<div class="grid">{"".join(ef)}</div>{pie}</section>'
    )

    # 4. Lectura
    frases = resumen(actual, anterior, nombre_resultado)[1:5] if lectura else []
    if frases:
        items = "".join(f"<li>{escape(f)}</li>" for f in frases)
        diapositivas.append(
            f'<section class="slide"><div class="etiqueta">{etq}</div><h2>Lo que nos dicen los datos</h2>'
            f'<ul class="lectura">{items}</ul>{pie}</section>'
        )

    # 5. Campañas, solo si hay más de una
    if len(actual.campanas) > 1:
        top = sorted(actual.campanas, key=lambda x: x.gasto, reverse=True)[:4]
        filas = "".join(
            _tile(fmt_entero(x.resultados),
                  f"{escape(x.nombre)}<br>{fmt_dinero(x.gasto, m)} · {fmt_dinero(x.costo_por_resultado, m)} c/u",
                  destacado=(i == 0))
            for i, x in enumerate(top)
        )
        diapositivas.append(
            f'<section class="slide"><div class="etiqueta">{etq}</div><h2>Resultados por campaña</h2>'
            f'<div class="grid">{filas}</div>{pie}</section>'
        )

    if contenido:
        diapositivas.extend(diapositivas_de_contenido(contenido, logo, agencia))

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(_titulo_periodo(actual))} · {escape(cliente)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>:root{{--acento:{escape(acento)}}}{CSS}</style>
</head>
<body>
{''.join(diapositivas)}
</body>
</html>
"""


def _singular(texto: str) -> str:
    """'Conversaciones iniciadas' -> 'conversación iniciada' (casos comunes)."""
    reemplazos = {
        "conversaciones iniciadas por whatsapp": "conversación iniciada por WhatsApp",
        "conversaciones iniciadas": "conversación iniciada",
        "conversaciones": "conversación",
        "clientes potenciales": "cliente potencial",
        "compras": "compra",
        "registros": "registro",
        "resultados": "resultado",
        "clics en el enlace": "clic en el enlace",
    }
    return reemplazos.get(texto.lower().strip(), texto)


# ---------- diapositivas desde un archivo de texto ----------
#
# Formato (una diapositiva por cada línea que empieza con #):
#
#   # Instagram | 1 al 30 nov          etiqueta pequeña de la diapositiva
#   ## Más seguidores y más mensajes   título
#   - 281 | seguidores nuevos (+37,1%) cifra destacada (cuadros; el primero va en color)
#   - Publicaciones: 12 piezas...      fila con nombre y descripción
#   - [4 al 15 nov] Publicar...        fila con fecha en color (para planes)
#   1. Confirmar la grabación          puntos numerados en cuadros
#   Texto suelto                       párrafo
#   > Fuente: Meta Business Suite      nota al pie
#   // comentario                      se ignora
#
# "#! Objetivo de diciembre" crea una diapositiva de fondo de color.
# Las diapositivas sin contenido debajo del título se omiten.

import re as _re


def leer_contenido(texto: str) -> list[dict]:
    diapositivas: list[dict] = []
    actual: Optional[dict] = None
    for linea in texto.splitlines():
        l = linea.strip()
        if not l or l.startswith("//"):
            continue
        if l.startswith("#") and not l.startswith("##"):
            destacada = l.startswith("#!")
            actual = {"etiqueta": l.lstrip("#!").strip(), "titulo": "", "bloques": [],
                      "nota": "", "destacada": destacada}
            diapositivas.append(actual)
            continue
        if actual is None:
            continue
        if l.startswith("##"):
            actual["titulo"] = l.lstrip("#").strip()
        elif l.startswith(">"):
            actual["nota"] = l[1:].strip()
        elif l.startswith("- ") and " | " in l:
            valor, _, txt = l[2:].partition(" | ")
            _agregar(actual, "cifras", (valor.strip(), txt.strip()))
        elif l.startswith("- [") and "]" in l:
            fecha, _, txt = l[3:].partition("]")
            _agregar(actual, "plan", (fecha.strip(), txt.strip()))
        elif l.startswith("- ") and ":" in l:
            nombre, _, txt = l[2:].partition(":")
            txt = txt.strip()
            _agregar(actual, "filas", (nombre.strip(), txt[:1].upper() + txt[1:]))
        elif _re.match(r"^\d+[.)]\s", l):
            _agregar(actual, "puntos", _re.sub(r"^\d+[.)]\s+", "", l))
        elif l.startswith("- "):
            _agregar(actual, "parrafo", l[2:].strip())
        else:
            _agregar(actual, "parrafo", l)
    return [d for d in diapositivas if d["bloques"]]


def _agregar(d: dict, tipo: str, valor) -> None:
    if d["bloques"] and d["bloques"][-1][0] == tipo:
        d["bloques"][-1][1].append(valor)
    else:
        d["bloques"].append((tipo, [valor]))


def diapositivas_de_contenido(items: list[dict], logo: Optional[Path], agencia: str) -> list[str]:
    salida = []
    for d in items:
        partes = []
        for tipo, valores in d["bloques"]:
            if tipo == "cifras":
                partes.append('<div class="grid">' + "".join(
                    _tile(escape(v), escape(t), destacado=(i == 0)) for i, (v, t) in enumerate(valores)
                ) + "</div>")
            elif tipo == "filas":
                partes.append('<div class="filas">' + "".join(
                    f'<div class="fila"><b>{escape(n)}</b><span>{escape(t)}</span></div>' for n, t in valores
                ) + "</div>")
            elif tipo == "plan":
                partes.append('<div class="filas plan">' + "".join(
                    f'<div class="fila"><b>{escape(f)}</b><span>{escape(t)}</span></div>' for f, t in valores
                ) + "</div>")
            elif tipo == "puntos":
                clase_grid = "grid tres" if len(valores) > 4 else "grid"
                partes.append(f'<div class="{clase_grid}">' + "".join(
                    f'<div class="tile punto"><div class="n">{i}</div><div>{escape(t)}</div></div>'
                    for i, t in enumerate(valores, 1)
                ) + "</div>")
            else:
                partes.append('<div class="parrafo">' + "<br>".join(escape(p) for p in valores) + "</div>")
        nota = f"<span>{escape(d['nota'])}</span>" if d["nota"] else "<span></span>"
        pie = f'<div class="pie">{nota}{_logo_html(logo, agencia, "logo-pie")}</div>'
        clase = "slide destacada" if d["destacada"] else "slide"
        titulo = f"<h2>{escape(d['titulo'])}</h2>" if d["titulo"] else ""
        salida.append(
            f'<section class="{clase}"><div class="etiqueta">{escape(d["etiqueta"])}</div>'
            f'{titulo}{"".join(partes)}{pie}</section>'
        )
    return salida


CSS += """
.filas{display:flex;flex-direction:column}
.fila{display:grid;grid-template-columns:330px 1fr;gap:36px;padding:20px 0;border-bottom:1px dashed #2e2e2e;font-size:23px}
.fila:last-child{border-bottom:none}
.fila b{font-weight:700;color:#fff}
.fila span{color:#d6d6d6}
.plan .fila{padding:17px 0}
.plan .fila b{color:var(--acento);text-transform:uppercase;font-weight:800;font-size:20px;letter-spacing:.03em}
.punto{font-size:23px;line-height:1.4;color:#eee;min-height:0}
.punto .n{color:var(--acento);font-size:38px;font-weight:800;margin-bottom:6px}
.parrafo{font-size:27px;line-height:1.45;color:#e8e8e8;max-width:980px;margin-bottom:24px}
.grid.tres{grid-template-columns:1fr 1fr 1fr}\n.grid.tres .punto{font-size:21px;padding:22px 24px}\n.slide.destacada{background:var(--acento);padding-top:200px}
.destacada .etiqueta{color:#fff;font-weight:700}
.destacada .etiqueta::before{display:none}
.destacada h2{font-size:72px;line-height:1.05;max-width:1000px;margin:20px 0 26px}
.destacada .parrafo{color:#fff}
.destacada .pie{color:#fff}
"""
