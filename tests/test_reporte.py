import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from reporte_meta.fuentes import api, csv_meta
from reporte_meta.html import fmt_dinero, generar_html
from reporte_meta.modelos import Metricas, Periodo, total_campanas, variacion

EJEMPLOS = Path(__file__).resolve().parent.parent / "ejemplos"


class TestPeriodo(unittest.TestCase):
    def test_anterior_misma_duracion(self):
        p = Periodo(date(2026, 11, 1), date(2026, 11, 30))
        a = p.anterior()
        self.assertEqual(a, Periodo(date(2026, 10, 2), date(2026, 10, 31)))
        self.assertEqual(a.dias, p.dias)

    def test_meses(self):
        self.assertEqual(Periodo.mes(2026, 2), Periodo(date(2026, 2, 1), date(2026, 2, 28)))
        self.assertEqual(Periodo.mes(2026, 12).hasta, date(2026, 12, 31))
        self.assertEqual(Periodo.mes(2026, 1).mes_anterior(), Periodo.mes(2025, 12))

    def test_mes_anterior_cli(self):
        from reporte_meta.cli import _mes
        self.assertEqual(_mes("anterior", hoy=date(2026, 12, 2)), Periodo.mes(2026, 11))
        self.assertEqual(_mes("2026-03"), Periodo.mes(2026, 3))

    def test_fechas_invertidas(self):
        with self.assertRaises(ValueError):
            Periodo(date(2026, 11, 30), date(2026, 11, 1))


class TestMetricas(unittest.TestCase):
    def test_derivadas(self):
        m = Metricas("x", gasto=100, impresiones=10000, alcance=4000, clics=200, resultados=10)
        self.assertAlmostEqual(m.ctr, 2.0)
        self.assertAlmostEqual(m.cpc, 0.5)
        self.assertAlmostEqual(m.cpm, 10.0)
        self.assertAlmostEqual(m.costo_por_resultado, 10.0)
        self.assertAlmostEqual(m.frecuencia, 2.5)
        self.assertAlmostEqual(m.tasa_conversion, 5.0)

    def test_sin_denominador_no_inventa(self):
        m = Metricas("x", gasto=50)
        self.assertIsNone(m.ctr)
        self.assertIsNone(m.costo_por_resultado)
        self.assertIsNone(m.frecuencia)

    def test_total_no_suma_alcance(self):
        t = total_campanas([Metricas("a", alcance=100), Metricas("b", alcance=100)])
        self.assertIsNone(t.alcance)

    def test_variacion(self):
        self.assertAlmostEqual(variacion(110, 100), 10.0)
        self.assertIsNone(variacion(10, 0))
        self.assertIsNone(variacion(None, 5))


class TestCsv(unittest.TestCase):
    def test_numeros_regionales(self):
        self.assertEqual(csv_meta.numero("1234.5"), 1234.5)
        self.assertEqual(csv_meta.numero("1,234.50"), 1234.5)
        self.assertEqual(csv_meta.numero("1.234,50"), 1234.5)
        self.assertEqual(csv_meta.numero("12,5"), 12.5)
        self.assertEqual(csv_meta.numero("1,234"), 1234)
        self.assertEqual(csv_meta.numero(""), 0)

    def test_lee_ejemplo(self):
        d = csv_meta.leer_csv(EJEMPLOS / "noviembre.csv")
        self.assertEqual(d.periodo, Periodo(date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual(d.moneda, "USD")
        self.assertEqual(len(d.campanas), 4)
        self.assertAlmostEqual(d.cuenta.gasto, 983.0)
        self.assertEqual(d.cuenta.resultados, 158)
        self.assertIsNone(d.cuenta.alcance)

    def test_punto_y_coma_y_columna_personalizada(self):
        ruta = Path(tempfile.mkdtemp()) / "datos.csv"
        ruta.write_text(
            "Campaign name;Amount spent (COP);Impressions;Clientes potenciales\n"
            "A;150.000,00;1000;5\n",
            encoding="utf-8",
        )
        try:
            d = csv_meta.leer_csv(
                ruta,
                Periodo(date(2026, 1, 1), date(2026, 1, 31)),
                {"resultados": "Clientes potenciales"},
            )
        finally:
            ruta.unlink()
        self.assertEqual(d.moneda, "COP")
        self.assertEqual(d.cuenta.gasto, 150000)
        self.assertEqual(d.cuenta.resultados, 5)
        self.assertIsNone(d.cuenta.alcance)  # no hay columna de alcance

    def test_una_campana_usa_su_alcance(self):
        ruta = Path(tempfile.mkdtemp()) / "datos.csv"
        ruta.write_text("Campaign name,Amount spent (COP),Impressions,Reach\nA,1000,500,200\n",
                        encoding="utf-8")
        try:
            d = csv_meta.leer_csv(ruta, Periodo(date(2026, 1, 1), date(2026, 1, 31)))
        finally:
            ruta.unlink()
        self.assertEqual(d.cuenta.alcance, 200)
        self.assertAlmostEqual(d.cuenta.frecuencia, 2.5)

    def test_falta_columna(self):
        ruta = Path(tempfile.mkdtemp()) / "datos.csv"
        ruta.write_text("Foo,Bar\n1,2\n", encoding="utf-8")
        try:
            with self.assertRaises(csv_meta.ErrorCsv):
                csv_meta.leer_csv(ruta)
        finally:
            ruta.unlink()


class TestApi(unittest.TestCase):
    def test_lee_y_pagina(self):
        llamadas = []

        def falso(url):
            llamadas.append(url)
            q = parse_qs(urlparse(url).query)
            if q.get("level") == ["account"]:
                return {"data": [{"spend": "100.5", "impressions": "5000", "reach": "2000",
                                  "inline_link_clicks": "80", "account_currency": "COP",
                                  "actions": [{"action_type": "lead", "value": "7"},
                                              {"action_type": "link_click", "value": "90"}]}]}
            if "pagina2" in url:
                return {"data": [{"campaign_name": "B", "spend": "40", "impressions": "2000",
                                  "inline_link_clicks": "30",
                                  "actions": [{"action_type": "lead", "value": "3"}]}]}
            self.assertEqual(json.loads(q["time_range"][0]), {"since": "2026-11-01", "until": "2026-11-30"})
            return {"data": [{"campaign_name": "A", "spend": "60.5", "impressions": "3000",
                              "inline_link_clicks": "50",
                              "actions": [{"action_type": "lead", "value": "4"}]}],
                    "paging": {"next": "https://graph.facebook.com/pagina2"}}

        d = api.leer_periodo("123", "tok", Periodo(date(2026, 11, 1), date(2026, 11, 30)),
                             "lead", descargar=falso)
        self.assertIn("/act_123/insights", llamadas[0])
        self.assertEqual(d.moneda, "COP")
        self.assertEqual(d.cuenta.resultados, 7)
        self.assertEqual(d.cuenta.alcance, 2000)
        self.assertEqual([c.nombre for c in d.campanas], ["A", "B"])

    def test_error_meta(self):
        with self.assertRaises(api.ErrorApiMeta):
            api.leer_periodo("1", "t", Periodo(date(2026, 1, 1), date(2026, 1, 2)), "lead",
                             descargar=lambda u: {"error": {"message": "Token inválido"}})


class TestHtml(unittest.TestCase):
    def test_reporte_completo(self):
        act = csv_meta.leer_csv(EJEMPLOS / "noviembre.csv")
        ant = csv_meta.leer_csv(EJEMPLOS / "octubre.csv")
        html = generar_html(act, ant, "Clínica <Demo>", "Conversaciones", "Mi agencia")
        self.assertIn("Clínica &lt;Demo&gt;", html)  # escapa HTML
        self.assertIn("01/11/2026 al 30/11/2026", html)
        self.assertIn("Comparado con: 02/10/2026 al 31/10/2026", html)
        self.assertIn("Reconocimiento de marca", html)
        self.assertIn("sin generar resultados", html)
        self.assertIn("nueva", html)

    def test_presentacion(self):
        from reporte_meta.presentacion import generar_presentacion
        act = csv_meta.leer_csv(EJEMPLOS / "noviembre.csv", Periodo.mes(2026, 11))
        ant = csv_meta.leer_csv(EJEMPLOS / "octubre.csv", Periodo.mes(2026, 10))
        html = generar_presentacion(act, ant, "Dra. Demo", "Conversaciones iniciadas por WhatsApp",
                                    "Agencia", hoy=date(2026, 12, 2))
        self.assertIn("Resultados de noviembre", html)
        self.assertIn("diciembre de 2026", html)
        self.assertIn("META ADS | 1 AL 30 NOV", html)
        self.assertIn("conversaciones iniciadas por WhatsApp", html)
        self.assertIn("por cada conversación iniciada por WhatsApp", html)
        self.assertIn("Resultados por campaña", html)
        self.assertEqual(html.count('class="slide'), 5)

    def test_cambios_principal_sin_lectura(self):
        from reporte_meta.presentacion import generar_presentacion
        act = csv_meta.leer_csv(EJEMPLOS / "noviembre.csv", Periodo.mes(2026, 11))
        ant = csv_meta.leer_csv(EJEMPLOS / "octubre.csv", Periodo.mes(2026, 10))
        html = generar_presentacion(act, ant, "Dra. Demo", "Resultados", "Agencia",
                                    cambios="principal", lectura=False)
        self.assertEqual(html.count('class="cambio'), 1)
        self.assertNotIn("(antes", html)
        self.assertNotIn("Lo que nos dicen los datos", html)
        html = generar_presentacion(act, ant, "Dra. Demo", cambios="ninguno")
        self.assertEqual(html.count('class="cambio'), 0)
        self.assertNotIn("Cambios frente", html)

    def test_contenido(self):
        from reporte_meta.presentacion import diapositivas_de_contenido, leer_contenido
        items = leer_contenido((EJEMPLOS / "contenido-2026-11.md").read_text(encoding="utf-8")
                               + "\n# Vacía\n## Sin cuerpo\n// nada\n")
        self.assertEqual(len(items), 5)  # la vacía se omite
        self.assertEqual(items[0]["bloques"][0][0], "cifras")
        self.assertTrue(items[2]["destacada"])
        self.assertEqual(items[3]["bloques"][0], ("plan", [("1 al 15 dic", "Publicar los videos de noviembre"),
                                                           ("Sábado 6 dic", "Grabar los videos de diciembre")]))
        self.assertEqual(len(items[4]["bloques"][0][1]), 3)
        html = "".join(diapositivas_de_contenido(items, None, "Agencia"))
        self.assertIn("slide destacada", html)
        self.assertIn("Fuente: Meta Business Suite", html)

    def test_formato_moneda(self):
        self.assertEqual(fmt_dinero(1234.5, "USD"), "$1.234,50")
        self.assertEqual(fmt_dinero(150000, "COP"), "$150.000")


if __name__ == "__main__":
    unittest.main()
