"""Genera el reporte HTML. Un solo archivo, sin dependencias ni scripts externos."""

from __future__ import annotations

from datetime import datetime
from html import escape
from typing import Optional

from .modelos import DatosPeriodo, Metricas, variacion

# Monedas que normalmente no se muestran con decimales.
SIN_DECIMALES = {"COP", "CLP", "PYG", "JPY", "KRW", "VND", "ARS"}


# ---------- formato ----------

def _miles(n: float, decimales: int) -> str:
    s = f"{n:,.{decimales}f}"  # 1,234.56
    return s.replace(",", "\u0000").replace(".", ",").replace("\u0000", ".")


def fmt_entero(n: Optional[float]) -> str:
    return "–" if n is None else _miles(n, 0)


def fmt_dinero(n: Optional[float], moneda: str) -> str:
    if n is None:
        return "–"
    dec = 0 if moneda in SIN_DECIMALES and abs(n) >= 100 else 2
    return f"${_miles(n, dec)}"


def fmt_pct(n: Optional[float]) -> str:
    return "–" if n is None else f"{_miles(n, 2)}%"


def fmt_dec(n: Optional[float]) -> str:
    return "–" if n is None else _miles(n, 2)


# Para cada métrica: etiqueta, cómo leerla, formateador y si subir es bueno.
METRICAS = [
    ("gasto", "Inversión", "dinero", None),
    ("resultados", "Resultados", "entero", True),
    ("costo_por_resultado", "Costo por resultado", "dinero", False),
    ("impresiones", "Impresiones", "entero", True),
    ("alcance", "Alcance", "entero", True),
    ("frecuencia", "Frecuencia", "dec", None),
    ("clics", "Clics en el enlace", "entero", True),
    ("ctr", "CTR (enlace)", "pct", True),
    ("cpc", "CPC (enlace)", "dinero", False),
    ("cpm", "CPM", "dinero", False),
    ("tasa_conversion", "Clic a resultado", "pct", True),
]


def _fmt(valor: Optional[float], tipo: str, moneda: str) -> str:
    if tipo == "dinero":
        return fmt_dinero(valor, moneda)
    if tipo == "pct":
        return fmt_pct(valor)
    if tipo == "dec":
        return fmt_dec(valor)
    return fmt_entero(valor)


def _delta_html(actual: Optional[float], anterior: Optional[float], subir_es_bueno: Optional[bool]) -> str:
    v = variacion(actual, anterior)
    if v is None:
        return '<span class="delta neutro">sin comparación</span>'
    if abs(v) < 0.05:
        return '<span class="delta neutro">= igual</span>'
    flecha = "▲" if v > 0 else "▼"
    if subir_es_bueno is None:
        clase = "neutro"
    else:
        clase = "bien" if (v > 0) == subir_es_bueno else "mal"
    return f'<span class="delta {clase}">{flecha} {_miles(abs(v), 1)}%</span>'


# ---------- resumen en texto ----------

def resumen(act: DatosPeriodo, ant: Optional[DatosPeriodo], nombre_resultado: str) -> list[str]:
    """Frases cortas en lenguaje de cliente. Solo afirma lo que los datos muestran."""
    c, m = act.cuenta, act.moneda
    frases = [
        f"Se invirtieron {fmt_dinero(c.gasto, m)} y se consiguieron "
        f"{fmt_entero(c.resultados)} {(nombre_resultado[:1].lower() + nombre_resultado[1:])}"
        + (f" ({fmt_dinero(c.costo_por_resultado, m)} por resultado)." if c.costo_por_resultado else ".")
    ]
    if ant:
        p = ant.cuenta
        v_res = variacion(c.resultados, p.resultados)
        v_cpr = variacion(c.costo_por_resultado, p.costo_por_resultado)
        if v_res is not None:
            sentido = "más" if v_res > 0 else "menos"
            frases.append(
                f"Frente al periodo anterior hubo {_miles(abs(v_res), 1)}% {sentido} "
                f"{(nombre_resultado[:1].lower() + nombre_resultado[1:])}."
            )
        if v_cpr is not None and abs(v_cpr) >= 1:
            sentido = "bajó" if v_cpr < 0 else "subió"
            frases.append(f"El costo por resultado {sentido} {_miles(abs(v_cpr), 1)}%.")
        if c.frecuencia and c.frecuencia >= 3:
            frases.append(
                f"La frecuencia está en {fmt_dec(c.frecuencia)}: el público ya vio los anuncios "
                "varias veces, conviene renovar creativos o ampliar audiencia."
            )
    con_res = [x for x in act.campanas if x.resultados > 0 and x.costo_por_resultado]
    if len(con_res) >= 2:
        mejor = min(con_res, key=lambda x: x.costo_por_resultado)
        frases.append(
            f"La campaña más eficiente fue «{mejor.nombre}», con un costo por resultado de "
            f"{fmt_dinero(mejor.costo_por_resultado, m)}."
        )
    sin_res = [x for x in act.campanas if x.gasto > 0 and x.resultados == 0]
    if sin_res:
        gasto = sum(x.gasto for x in sin_res)
        if len(sin_res) == 1:
            texto = f"La campaña «{sin_res[0].nombre}» gastó {fmt_dinero(gasto, m)} sin generar resultados; vale la pena revisarla."
        else:
            texto = f"{len(sin_res)} campañas gastaron {fmt_dinero(gasto, m)} sin generar resultados; vale la pena revisarlas."
        frases.append(texto)
    return frases


# ---------- gráfica ----------

def _grafica_barras(campanas: list[Metricas], moneda: str) -> str:
    """Barras horizontales de inversión por campaña, con resultados al lado."""
    datos = sorted([c for c in campanas if c.gasto > 0], key=lambda c: c.gasto, reverse=True)[:10]
    if not datos:
        return ""
    alto_fila, ancho_etq, ancho_barra = 34, 230, 360
    alto = alto_fila * len(datos) + 10
    maximo = max(c.gasto for c in datos)
    partes = [
        f'<svg viewBox="0 0 {ancho_etq + ancho_barra + 220} {alto}" class="grafica" '
        'role="img" aria-label="Inversión por campaña">'
    ]
    for i, c in enumerate(datos):
        y = i * alto_fila + 6
        w = max(2, c.gasto / maximo * ancho_barra)
        nombre = c.nombre if len(c.nombre) <= 32 else c.nombre[:31] + "…"
        partes.append(
            f'<text x="{ancho_etq - 10}" y="{y + 16}" text-anchor="end" class="etq">{escape(nombre)}</text>'
            f'<rect x="{ancho_etq}" y="{y}" width="{w:.1f}" height="22" rx="4" class="barra"/>'
            f'<text x="{ancho_etq + w + 8:.1f}" y="{y + 16}" class="valor">{fmt_dinero(c.gasto, moneda)}'
            f' · {fmt_entero(c.resultados)} res.</text>'
        )
    partes.append("</svg>")
    return "".join(partes)


# ---------- documento ----------

CSS = """
:root{--tinta:#1f2328;--suave:#5d6670;--linea:#e4e7eb;--fondo:#f7f8fa;--acento:#2f5bea;
--bien:#127a3f;--mal:#c0362c}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
color:var(--tinta);background:var(--fondo);line-height:1.5}
main{max-width:980px;margin:0 auto;padding:40px 24px 64px}
header{border-bottom:1px solid var(--linea);padding-bottom:20px;margin-bottom:28px}
.marca{font-size:13px;color:var(--suave);text-transform:uppercase;letter-spacing:.08em}
h1{font-size:28px;margin:6px 0 4px}
h2{font-size:18px;margin:36px 0 12px}
.periodos{color:var(--suave);font-size:14px}
.resumen{background:#fff;border:1px solid var(--linea);border-radius:12px;padding:18px 22px}
.resumen li{margin:4px 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}
.kpi{background:#fff;border:1px solid var(--linea);border-radius:12px;padding:14px 16px}
.kpi .nombre{font-size:13px;color:var(--suave)}
.kpi .valor{font-size:22px;font-weight:600;margin:2px 0}
.kpi .antes{font-size:12px;color:var(--suave)}
.delta{font-size:13px;font-weight:600}
.delta.bien{color:var(--bien)}.delta.mal{color:var(--mal)}.delta.neutro{color:var(--suave);font-weight:400}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--linea);border-radius:12px;
overflow:hidden;font-size:14px}
th,td{padding:10px 12px;text-align:right;border-bottom:1px solid var(--linea);white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
th{background:#fafbfc;font-weight:600;color:var(--suave);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:none}
.grafica{width:100%;height:auto;background:#fff;border:1px solid var(--linea);border-radius:12px;padding:10px}
.grafica .etq{font-size:12px;fill:var(--tinta)}
.grafica .valor{font-size:12px;fill:var(--suave)}
.grafica .barra{fill:var(--acento)}
footer{margin-top:40px;font-size:12px;color:var(--suave)}
@media print{body{background:#fff}main{padding:0}.kpi,table,.resumen,.grafica{break-inside:avoid}}
"""


def _nota_periodos(actual: DatosPeriodo, anterior: Optional[DatosPeriodo]) -> str:
    if not anterior:
        return "Datos de un solo periodo, sin comparación."
    a, b = actual.periodo.dias, anterior.periodo.dias
    if a == b:
        return "Las variaciones comparan dos periodos de la misma duración, no datos acumulados."
    return (
        f"Las variaciones comparan dos periodos de distinta duración ({a} y {b} días), "
        "no datos acumulados. Tenlo en cuenta al leer los totales."
    )


def generar_html(
    actual: DatosPeriodo,
    anterior: Optional[DatosPeriodo],
    cliente: str,
    nombre_resultado: str = "Resultados",
    agencia: str = "",
) -> str:
    m = actual.moneda
    c = actual.cuenta
    p = anterior.cuenta if anterior else None

    kpis = []
    for attr, etiqueta, tipo, subir_bueno in METRICAS:
        if attr == "resultados":
            etiqueta = nombre_resultado
        va = getattr(c, attr)
        vp = getattr(p, attr) if p else None
        if attr in ("alcance", "frecuencia") and va is None:
            continue  # alcance no disponible: mejor ocultarlo que mostrar una cifra inflada
        antes = f'<div class="antes">Antes: {_fmt(vp, tipo, m)}</div>' if p else ""
        delta = _delta_html(va, vp, subir_bueno) if p else ""
        kpis.append(
            f'<div class="kpi"><div class="nombre">{escape(etiqueta)}</div>'
            f'<div class="valor">{_fmt(va, tipo, m)}</div>{delta}{antes}</div>'
        )

    previas = {x.nombre: x for x in (anterior.campanas if anterior else [])}
    filas = []
    for camp in sorted(actual.campanas, key=lambda x: x.gasto, reverse=True):
        prev = previas.get(camp.nombre)
        delta_cpr = (
            _delta_html(camp.costo_por_resultado, prev.costo_por_resultado, False)
            if prev else '<span class="delta neutro">nueva</span>' if anterior else ""
        )
        filas.append(
            "<tr>"
            f"<td>{escape(camp.nombre)}</td>"
            f"<td>{fmt_dinero(camp.gasto, m)}</td>"
            f"<td>{fmt_entero(camp.resultados)}</td>"
            f"<td>{fmt_dinero(camp.costo_por_resultado, m)}</td>"
            + (f"<td>{delta_cpr}</td>" if anterior else "")
            + f"<td>{fmt_pct(camp.ctr)}</td>"
            f"<td>{fmt_dinero(camp.cpc, m)}</td>"
            "</tr>"
        )
    col_delta = "<th>Cambio costo/res.</th>" if anterior else ""

    periodos = f"Periodo: {actual.periodo.etiqueta()}"
    if anterior:
        periodos += f"<br>Comparado con: {anterior.periodo.etiqueta()}"

    frases = "".join(f"<li>{escape(f)}</li>" for f in resumen(actual, anterior, nombre_resultado))
    nota_alcance = (
        "" if c.alcance is not None else
        "<p>El alcance total no se muestra porque la fuente no trae el alcance deduplicado de la "
        "cuenta, y sumar el de cada campaña lo inflaría.</p>"
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reporte Meta Ads · {escape(cliente)}</title>
<style>{CSS}</style>
</head>
<body><main>
<header>
<div class="marca">{escape(agencia) if agencia else "Reporte de Meta Ads"}</div>
<h1>{escape(cliente)}</h1>
<div class="periodos">{periodos}</div>
</header>

<h2>En resumen</h2>
<ul class="resumen">{frases}</ul>

<h2>Indicadores de la cuenta</h2>
<div class="kpis">{''.join(kpis)}</div>

<h2>Inversión por campaña</h2>
{_grafica_barras(actual.campanas, m)}

<h2>Detalle por campaña</h2>
<table>
<thead><tr><th>Campaña</th><th>Inversión</th><th>{escape(nombre_resultado)}</th><th>Costo/res.</th>{col_delta}<th>CTR</th><th>CPC</th></tr></thead>
<tbody>{''.join(filas)}</tbody>
</table>

<footer>
<p>Valores en {escape(m)}. {_nota_periodos(actual, anterior)}
Los resultados dependen de la configuración de atribución de la cuenta en Meta.</p>
{nota_alcance}
<p>Generado el {datetime.now():%d/%m/%Y} con reporte-meta-ads.</p>
</footer>
</main></body>
</html>
"""
