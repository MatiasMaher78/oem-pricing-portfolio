# Automotive OEM Pricing ETL

[English](README.md) · [Español](README.es.md)

[Caso completo en el portfolio](https://matiasmaher78.github.io/automation/scripts/2026/01/23/precios-oem.html)

## Sistema implementado y arquitectura documentada

Diseñé, implementé y mantuve el ETL OEM original en Python, convirtiendo una ejecución semanal externalizada en un proceso interno. Me hice cargo de requisitos, extracción, reglas de calidad, recuperación y documentación operativa, y documenté su arquitectura con SQL, PostgreSQL, Apache Airflow, dbt y Azure Data Lake Gen2.

Mis lotes de Pricing procesaban **250–300 productos por semana**.

### Pipeline y decisiones técnicas

Procesaba lotes CSV/XLSX/XLS, conservaba los identificadores de pieza y OEM, normalizaba las consultas y recuperaba anuncios mediante HTTP con curl_cffi. Evolucioné desde automatización de navegador hacia HTTP para reducir la carga de ejecución. Parseaba HTML con BeautifulSoup, filtraba títulos por relevancia y aplicaba percentiles P5/P95 antes de calcular el rango de mercado sin IVA documentado.

```text
Airflow → lote CSV/XLSX/XLS → Python/Pandas + curl_cffi
→ ADLS Gen2: respuestas y observaciones → carga PostgreSQL
→ dbt-postgres: SQL, relevancia, P5/P95 y tests
→ Python: XLSX/CSV → equipo comercial → revisión y publicación ERP
```

`Units` representa anuncios válidos con coincidencia, no stock ni ventas. Mantuve los productos sin coincidencia para revisión, sin asignarles un precio automático. El equipo comercial calculaba márgenes, obtenía la revisión de dirección y cargaba los precios al ERP.

Incorporé cache persistente con TTL, reintentos controlados, comprobación de disponibilidad, checkpoints, logs, CLI y pruebas automatizadas. Conservé una salida CSV como alternativa ante fallos de exportación XLSX. Estas decisiones permitían recuperar lotes largos y mantener una entrega recurrente.

### Resultados y continuidad

El sistema original procesaba **250–300 productos semanales en aproximadamente cinco horas por lote**. Sustituí la dependencia de un proveedor cuya falta de disponibilidad podía retrasar la entrega **uno o dos días**. Entregué el pipeline en **octubre de 2026**, operativo, documentado y con pruebas; el relato de entrega documenta su continuidad como servicio semanal interno. Las cifras corresponden al sistema Python original.

### Orquestación, almacenamiento y transformación

Documenté las siguientes responsabilidades para separar adquisición, persistencia, transformación SQL y entrega. La implementación verificada y los resultados históricos corresponden al ETL Python original; los componentes SQL/cloud describen la arquitectura documentada.

| Componente | Responsabilidad en el pipeline |
|---|---|
| Apache Airflow | Coordinar el lote semanal, extracción, carga, modelos dbt, controles y exportación; recuperar tareas fallidas. |
| Azure Data Lake Gen2 | Conservar entradas, respuestas, observaciones y reportes versionados por lote. |
| Loader Python y PostgreSQL | Cargar observaciones desde ADLS de forma transaccional; PostgreSQL ejecuta las transformaciones SQL. |
| dbt Core con `dbt-postgres` | Modelar staging y agregaciones por contexto OEM, aplicar reglas de relevancia y P5/P95 especificadas y ejecutar tests de unicidad, relaciones y rangos. |
| Exportador Python | Generar XLSX/CSV desde el resultado aprobado para revisión comercial. |

En la arquitectura documentada, las claves estables de lote y las cargas idempotentes permiten recuperar tareas sin duplicar resultados. Las observaciones se agregan por contexto OEM y se vinculan a las piezas sin multiplicar conteos. Airflow coordina carga PostgreSQL, modelos y tests dbt y exportación. Los snapshots conservados en ADLS permiten reproducir una ejecución sin tratar precios actuales como observaciones históricas.

**Stack:** Python · SQL · Pandas · curl_cffi · PostgreSQL · Apache Airflow · dbt · dbt-postgres · Azure Data Lake Gen2 · pytest. Conservé BeautifulSoup para parseo y XLSX/CSV para entrega.

### Evidencia pública

El [núcleo sanitizado en GitHub](https://github.com/MatiasMaher78/oem-pricing-portfolio) usa Books to Scrape. Conserva extracción, parseo, percentiles, cache y pruebas con fixtures; no incluye entrada OEM real, relevancia, `Units`, checkpoints, comprobación de disponibilidad ni fallback CSV del sistema privado.

![Flujo empresarial — no es infraestructura ejecutable incluida en la demo.](assets/architecture/pricing-pipeline-es.svg)

## Demo pública y alcance ejecutable

El código público ejecuta el núcleo HTTP contra [Books to Scrape](https://books.toscrape.com). No contiene el pipeline empresarial completo ni instala SQL/PostgreSQL, Apache Airflow, dbt, dbt-postgres o servicios de ADLS. La tabla y el diagrama anteriores describen el sistema empresarial; los comandos siguientes corresponden exclusivamente a esta demo.

| Incluido en la demo | Exclusivo del sistema privado |
|---|---|
| Cliente HTTP curl_cffi, parseo BeautifulSoup | Entrada de lotes OEM CSV/XLSX/XLS y relevancia por título |
| P5/P95 con fallback de muestra pequeña | Conteo Units por pieza |
| Cache TTL y retries con backoff fijo | Checkpoints y comprobación previa de disponibilidad |
| Log de anomalías y fixtures pytest | Fallback CSV si falla la exportación XLSX |

### Funcionamiento local

El scraper recorre páginas de libros, extrae título, precio, disponibilidad, rating, página de origen y URL. Genera `Output/books_output.xlsx`, `Output/summary.json` y `Output/cache.json`. Solo crea `Output/detection_log.txt` cuando detecta anomalías: estados 403/429/503, HTML inválido, retries agotados o configuración incorrecta.

Elegí curl_cffi para extracción HTTP sin navegador y BeautifulSoup para selectores legibles comprobables con HTML local. `filter_prices_for_minmax()` usa P5/P95 y recupera la muestra original si el filtro conserva demasiado pocos valores. La cache guarda `cached_at` y caduca según `CACHE_TTL_DAYS`. El backoff de esta demo es fijo —2, 5 y 10 segundos por defecto— con jitter entre páginas.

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

Este comando accede al sandbox público; escribe XLSX, actualiza cache, imprime el resumen y crea el log de detecciones solo si hay anomalías. La sincronización documental no ejecuta este comando.

## Licencia

MIT
