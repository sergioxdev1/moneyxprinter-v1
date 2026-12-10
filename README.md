# Money X Printer

<img src="Frontend/assets/axolotl.png" alt="Axolote con lentes oscuros, diente de oro y billetes rosados" width="220" />

Un estudio local para crear videos verticales con guion, voz, clips y subtítulos.
Interfaz en español, tema oscuro y acentos amarillo, verde, fucsia y púrpura inspirados en Pixcomp.
Basado en [MoneyPrinter de FujiwaraChoki](https://github.com/FujiwaraChoki/MoneyPrinter),
conservando su licencia MIT y atribución.

## Qué incluye

- Guion y metadatos con modelos locales de Ollama.
- Guion revisado opcional, narrado sin que la IA lo reescriba.
- Voz en español de México por defecto y otras voces disponibles.
- Clips locales o búsqueda con la API de Pexels.
- Dibujos 2D generados con ComfyUI local, sin créditos ni membresía, y movimiento suave por escena.
- Subtítulos discretos, grandes o video sin texto sobre las imágenes.
- Subtítulos locales y montaje vertical con MoviePy; música y subida a YouTube opcionales.
- Cola de trabajos con API Flask, worker, SQLite local o Postgres en Docker.
- Logo propio: axolote con lentes oscuros, diente de oro y faja de billetes rosados.

## Ejecutar localmente

Para generar dibujos automáticamente, prepara el motor según [Dibujos locales](docs/local-visuals.md).
La configuración de abajo conserva la prueba anterior con clips: en la interfaz elige **Clips de video**.

Requisitos: Python 3.11+, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com/),
FFmpeg e ImageMagick en el PATH. El texto se genera localmente; la voz y los clips de Pexels usan servicios externos.

```sh
git clone https://github.com/sergioxdev1/moneyxprinter-v1.git
cd moneyxprinter-v1
uv sync --frozen --group dev
```

Copia `.env.example` a `.env` (`Copy-Item .env.example .env` en PowerShell).
Para probar sin una clave de Pexels, configura:

```dotenv
LOCAL_STOCK_DIR="stock"
OLLAMA_BASE_URL="http://localhost:11434"
OLLAMA_MODEL="qwen2.5:1.5b"
RENDER_PRESET="ultrafast"
```

Arranca Ollama y prepara el modelo y los clips:

```sh
ollama serve
# En otra terminal:
ollama pull qwen2.5:1.5b
uv run python scripts/create_demo_clips.py
```

Abre tres terminales desde la raíz del proyecto:

```sh
uv run python Backend/main.py
uv run python Backend/worker.py
uv run python -m http.server 3000 --bind 127.0.0.1 --directory Frontend
```

Abre **http://localhost:3000**, escribe el tema y elige **Generar video**.
En **Personalizar video** puedes añadir un guion revisado, cambiar la voz y ajustar subtítulos.
El resultado se guarda en `output.mp4` en la raíz. El estado final permanece visible en la interfaz.

Si ya tienes una clave de Pexels, deja `LOCAL_STOCK_DIR` vacío y configura `PEXELS_API_KEY`.
El módulo de voz actual no utiliza `TIKTOK_SESSION_ID`.
Para español, se detecta una fuente del sistema con tildes y ñ; puedes indicar otra mediante `VIDEO_FONT`.

## Generar desde un comando o desde el chat

Con Ollama y los clips preparados:

```sh
uv run python scripts/generate_video.py --tema "Mi próximo video" --guion examples/guion-es.txt --modo stock --salida demo.mp4
```

Guarda el MP4 en `output/demo.mp4`. Sin `--guion`, Ollama genera el texto.
Con ComfyUI preparado usa `--modo illustrated --escenas 4 --subtitulos minimal`.
También puedes reutilizar PNG/JPEG/WebP con `LOCAL_IMAGE_DIR` y `--modo images`.
Ejecuta una generación a la vez: el motor original comparte archivos temporales.
Revisa guion y metadatos de noticias antes de publicar: los modelos pequeños pueden inventar datos.
Los clips de demo son ilustraciones, no grabaciones de productos reales.

## Desarrollo

```sh
uv run python -m compileall Backend scripts
uv run pytest
node --check Frontend/app.js
git diff --check
```

Todos los cambios se proponen en una rama mediante **pull request** para aprobación del propietario.
No se hace merge automático. Consulta [CONTRIBUTING.md](CONTRIBUTING.md) y [AGENTS.md](AGENTS.md).

- [Marca, colores y prompt del logo](docs/brand.md)
- [Configuración](docs/configuration.md)
- [Prueba desde el chat](docs/chat-test.md)
- [Arquitectura](docs/architecture.md)
- [Solución de problemas](docs/troubleshooting.md)

No se versionan claves, modelos, dependencias instaladas, bases de datos, logs ni videos generados.
Se conserva la licencia original en [LICENSE](LICENSE).
