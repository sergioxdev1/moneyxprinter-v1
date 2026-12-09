# Usar Money X Printer desde el chat

El chat puede ejecutar el checkout mediante `scripts/generate_video.py`. Los scripts
usan rutas relativas al repositorio y no dependen de la carpeta personal del autor.

```sh
uv run python scripts/create_demo_clips.py
uv run python scripts/generate_video.py --tema "Mi próximo video" --guion examples/guion-es.txt --salida demo.mp4
```

El comando usa el pipeline original y copia el MP4 a `output/demo.mp4`.
También puedes usar la interfaz y la cola: `POST /api/generate` devuelve `jobId`;
`GET /api/jobs/<id>` y `GET /api/jobs/<id>/events` muestran el estado y el progreso.

`LOCAL_STOCK_DIR` habilita MP4/MOV/WebM locales. `scriptText` permite un guion revisado
sin reescritura; la interfaz lo expone como “Guion revisado”. Si está vacío,
Ollama genera el texto. Los metadatos siguen siendo generados por Ollama.

La prueba inicial en español detectó afirmaciones no respaldadas del modelo pequeño y
problemas de la fuente original con tildes y ñ. Se añadió un guion revisado y la selección
de una fuente del sistema. La corrección tipográfica final conservó voz y tiempos originales.

El worker limpia `temp/` y `subtitles/` antes de cada trabajo. Conserva clips en `stock/`
y exporta los resultados antes de la siguiente generación. Ejecuta los trabajos secuencialmente.
No se terminan globalmente procesos FFmpeg ajenos.

No se incluyen modelos, binarios de herramientas ni configuraciones personales en Git.
Instala las dependencias con `uv sync --frozen` y Ollama desde su sitio oficial.
