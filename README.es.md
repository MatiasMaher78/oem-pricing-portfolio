# Automotive OEM Pricing ETL

[English](README.md) · [Español](README.es.md) · [Portfolio](https://matiasmaher78.github.io/automation/scripts/2026/01/23/precios-oem.html)

Diseñé, implementé y mantuve el ETL OEM original en Python, convirtiendo una ejecución semanal externalizada en un proceso interno. Me hice cargo de requisitos, extracción, reglas de calidad, recuperación y documentación operativa.

El sistema original procesaba **250–300 productos semanales en aproximadamente cinco horas por lote**. Sustituí la dependencia de un proveedor cuya falta de disponibilidad podía retrasar la entrega **uno o dos días**. Entregué el pipeline en **octubre de 2026**, operativo, documentado y con pruebas; dejé constancia de su continuidad semanal en la documentación de traspaso. Las cifras corresponden al sistema Python original.

## Flujo que construí

![Automotive OEM Pricing ETL](assets/architecture/pricing-original-es.svg)

**Stack:** Python · Pandas · curl_cffi · BeautifulSoup · HTTP Web Scraping · ETL · pytest · CLI · XLSX/CSV.

## Demo pública y alcance ejecutable

En esta demo publico el núcleo HTTP con Books to Scrape: extracción, parseo, percentiles, caché y pruebas con fixtures. Conservé fuera de la demo los datos OEM, las reglas de relevancia empresariales y los artefactos privados.

| Incluido en la demo | Exclusivo del sistema privado |
|---|---|
| Cliente HTTP curl_cffi, parseo BeautifulSoup | Entrada de lotes OEM CSV/XLSX/XLS y relevancia por título |
| P5/P95 con fallback de muestra pequeña | Conteo Units por pieza |
| Caché con TTL y reintentos con backoff fijo | Checkpoints y comprobación previa de disponibilidad |
| Log de anomalías y fixtures pytest | Fallback CSV si falla la exportación XLSX |

### Funcionamiento local

El scraper recorre páginas de libros, extrae título, precio, disponibilidad, rating, página de origen y URL. Genera `Output/books_output.xlsx`, `Output/summary.json` y `Output/cache.json`. Solo crea `Output/detection_log.txt` cuando detecta anomalías: estados 403/429/503, HTML inválido, retries agotados o configuración incorrecta.

Elegí curl_cffi para extracción HTTP sin navegador y BeautifulSoup para selectores legibles comprobables con HTML local. `filter_prices_for_minmax()` usa P5/P95 y recupera la muestra original si el filtro conserva demasiado pocos valores. La caché guarda `cached_at` y caduca según `CACHE_TTL_DAYS`. El backoff de esta demo es fijo —2, 5 y 10 segundos por defecto— con jitter entre páginas.

### Estructura

```text
scraper.py
tests/fixtures/books_page.html
tests/test_scraper.py
.env.example
requirements.txt
requirements-dev.txt
pyproject.toml
LICENSE
README.md
README.es.md
assets/architecture/
```

Las carpetas de runtime, como `Output/`, quedan ignoradas por Git.

### Instalación

```bash
python -m venv .venv

# Windows
.\.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

Archivo de entorno opcional:

```bash
cp .env.example .env
```

Valores predeterminados del sandbox público:

```text
TARGET_BASE_URL=https://books.toscrape.com
CACHE_TTL_DAYS=7
```

### Ejecución

```bash
python scraper.py --batch 40 --start 0 --delay 0.2 --timeout 30 --max-pages 3
```

| Opción | Función |
|---|---|
| `--batch` | Cantidad de libros que se exportan |
| `--start` | Offset inicial de elementos, base cero |
| `--delay` | Demora base entre páginas, con jitter |
| `--timeout` | Timeout HTTP en segundos |
| `--max-pages` | Máximo de páginas a recorrer |
| `--output-folder` | Carpeta de salida del runtime |
| `--verbose` | Reservado para diagnósticos locales más detallados |

### Pruebas

Los tests usan fixtures HTML locales y no requieren internet:

```bash
python -m pytest -q
```

Cubren parseo, extracción de precios, P5/P95 y fallback, normalización de consultas, TTL y logs de respuestas sospechosas/HTML inválido. Una ejecución limpia no genera ruido en el log de detecciones.

### Smoke test manual opcional

```bash
python scraper.py --batch 5 --start 0 --delay 0.2 --timeout 30 --max-pages 1
```

Este comando accede al sandbox público; escribe XLSX, actualiza caché, imprime el resumen y crea el log de detecciones solo si hay anomalías.

## Licencia

MIT
