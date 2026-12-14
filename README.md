# reporte-meta-ads

Reportes de Meta Ads en español, listos para enviar al cliente, en un solo comando.

Genera un archivo HTML con resumen en lenguaje sencillo, indicadores de la cuenta, inversión por campaña y comparación contra el periodo anterior. Se abre en cualquier navegador y se puede imprimir a PDF.

![Ejemplo de reporte](ejemplos/captura.png)

Abre [ejemplos/ejemplo.html](ejemplos/ejemplo.html) para ver el reporte completo.

## Por qué existe

Armar el reporte mensual a mano en Ads Manager toma tiempo y es fácil equivocarse. Los errores más comunes:

- **Comparar acumulado contra una ventana.** Si el reporte de este mes es acumulado y el del mes pasado no, las variaciones no significan nada. Esta herramienta siempre compara dos ventanas de fechas explícitas y de la misma duración, y las muestra en el reporte.
- **Sumar el alcance de las campañas.** Una persona puede ver varias campañas, así que la suma infla el alcance real. Aquí el alcance total solo aparece si viene deduplicado (desde la API o porque lo indicas tú).
- **Dividir entre cero.** Si una métrica no se puede calcular, se muestra "–" en vez de una cifra inventada.

## Instalación

Necesitas Python 3.9 o superior. No tiene dependencias externas.

```bash
pip install git+https://github.com/pollinolab/reporte-meta-ads.git
```

O clona el repo y ejecútalo directamente:

```bash
git clone https://github.com/pollinolab/reporte-meta-ads.git
cd reporte-meta-ads
python -m reporte_meta --help
```

## Uso rápido con CSV (sin token)

1. En el Administrador de anuncios, ve a la vista de **Campañas**, elige el rango de fechas y exporta la tabla como CSV. No uses desglose por día.
2. Haz lo mismo para el periodo anterior.
3. Ejecuta:

```bash
reporte-meta csv noviembre.csv --anterior octubre.csv --cliente "Clínica Sol" --agencia "Mi Agencia"
```

Prueba con los archivos de ejemplo del repo:

```bash
reporte-meta csv ejemplos/noviembre.csv --anterior ejemplos/octubre.csv --cliente "Clínica Demo"
```

Las columnas se reconocen en español e inglés (`Nombre de la campaña` / `Campaign name`, `Importe gastado (USD)` / `Amount spent (USD)`, etc.). Si tu exportación usa otro nombre, indícalo:

```bash
reporte-meta csv nov.csv --col-resultados "Clientes potenciales" --cliente "Clínica Sol"
```

Opciones útiles:

| Opción | Para qué |
| --- | --- |
| `--alcance 64200` | Alcance total de la cuenta (la fila de total de Ads Manager). Sin esto, el alcance y la frecuencia de la cuenta no se muestran. |
| `--alcance-anterior` | Lo mismo para el periodo anterior. |
| `--nombre-resultado "Conversaciones"` | Cómo se llaman los resultados en el reporte. |
| `--desde` / `--hasta` | Periodo, si tu CSV no trae las columnas de fecha. |
| `--mes 2026-11` | Mes calendario contra el mes anterior. |
| `--moneda COP` | Si no se puede detectar del CSV. |
| `-o archivo.html` | Nombre del archivo de salida. |

> Ojo con la columna **Resultados** de Ads Manager: si mezclas campañas con objetivos distintos (mensajes y formularios, por ejemplo), suma resultados de tipos diferentes. Para reportes limpios, usa una columna específica con `--col-resultados` o la opción de API.

## Uso con la API de Meta

```bash
export META_ACCESS_TOKEN="tu_token"
reporte-meta api --cuenta 1234567890 --desde 2026-11-01 --hasta 2026-11-30 \
  --resultado mensajes --cliente "Clínica Sol"
```

Por defecto compara con la ventana anterior de la misma duración (en el ejemplo, del 2 al 31 de octubre).

### Reporte mensual

Con `--mes` compara un mes calendario contra el anterior. `--mes anterior` toma el último mes completo, ideal para programarlo:

```bash
reporte-meta api --cuenta 1234567890 --mes anterior --resultado mensajes --cliente "Clínica Sol"
```

Como los meses no siempre tienen los mismos días, el reporte lo aclara al pie. Puedes elegir otra con `--comparar-desde` y `--comparar-hasta`, o desactivarla con `--sin-comparar`.

Atajos para `--resultado`:

| Atajo | action_type de Meta |
| --- | --- |
| `leads` (por defecto) | `lead` |
| `mensajes` | `onsite_conversion.messaging_conversation_started_7d` |
| `compras` | `purchase` |
| `registros` | `complete_registration` |
| `clics` | `link_click` |

También puedes pasar cualquier otro `action_type` directamente.

La versión de la API por defecto es `v26.0`. Meta publica versiones nuevas varias veces al año; si la tuya cambia, usa `--version-api`.

### Conseguir el token

Necesitas un token con el permiso `ads_read` sobre la cuenta publicitaria. Lo más estable para una agencia es un **usuario del sistema** en el Business Manager. Sigue la guía oficial de Meta: <https://developers.facebook.com/docs/marketing-api/get-started/authorization>

Nunca pongas el token dentro del código ni lo subas a GitHub. Úsalo como variable de entorno o guárdalo en un archivo `.env` en la carpeta desde donde ejecutas el comando (el `.gitignore` ya lo excluye):

```
META_ACCESS_TOKEN=tu_token
```

## Estilo presentación

Con `--estilo presentacion` el reporte sale como diapositivas 16:9, listas para guardar como PDF desde el navegador (Imprimir > Guardar como PDF). Puedes poner tu color y tu logo:

```bash
reporte-meta api --cuenta 1234567890 --mes anterior --resultado mensajes \
  --cliente "Clínica Sol" --agencia "Mi Agencia" \
  --estilo presentacion --color "#D41C2B" --logo logo.svg \
  --contenido "contenido/clinica-sol-{mes}.md"
```

### Diapositivas propias

Con `--contenido` agregas páginas escritas a mano (Instagram, lo que se hizo en el mes, objetivo, plan, pendientes del cliente). `{mes}` se reemplaza por el mes del reporte (ej. `2026-11`). Si el archivo no existe, el reporte sale solo con la parte de pauta.

```
# Instagram | 1 al 30 nov            etiqueta de la diapositiva
## Más seguidores y más mensajes     título
- 281 | seguidores nuevos (+37,1%)   cifras en cuadros (la primera va en color)
- Publicaciones: 12 piezas en feed   filas con nombre y descripción
- [4 al 15 nov] Publicar los videos  filas de plan con la fecha en color
1. Confirmar la grabación            puntos numerados
Texto suelto                         párrafo
> Fuente: Meta Business Suite        nota al pie
// comentario                        se ignora

#! Objetivo de diciembre             diapositiva con fondo de color
```

Mira el ejemplo completo en [ejemplos/contenido-2026-11.md](ejemplos/contenido-2026-11.md).

## Desarrollo

```bash
python -m unittest -v
```

Estructura:

```
reporte_meta/
  modelos.py        métricas, periodos y variaciones
  fuentes/api.py    lectura desde la Marketing API
  fuentes/csv_meta.py  lectura de exportaciones de Ads Manager
  html.py           el reporte
  cli.py            la línea de comandos
```

## Ideas para próximas versiones

- Desglose por conjunto de anuncios y por anuncio
- Gráfica de evolución diaria
- Logo del cliente y colores de marca
- Exportar a PDF directamente

Si quieres ayudar, abre un issue o un pull request.

## Licencia

MIT
