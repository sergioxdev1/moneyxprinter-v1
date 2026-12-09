# Dibujos 2D locales, sin membresía

Money X Printer puede generar las escenas con **ComfyUI ejecutándose en el equipo**.
No utiliza Higgsfield, Comfy Cloud ni nodos de pago en este modo. El cliente solo acepta
una dirección HTTP de loopback y envía un flujo de nodos estándar de Stable Diffusion.

El plan de escenas y el guion se preparan con Ollama. Cada imagen se genera en ComfyUI,
se anima con un zoom o desplazamiento suave y se monta una sola vez, en orden, durante
la narración. No se añaden títulos ni paneles de texto a las imágenes.

## Preparar el motor

Instala ComfyUI manualmente en un entorno separado del de Money X Printer:

- [Instalación oficial](https://docs.comfy.org/installation/manual_install).
- [PyTorch para tu gráfica](https://pytorch.org/get-started/locally/).
- Un checkpoint SD1.5 en `ComfyUI/models/checkpoints/`, por ejemplo el
  [modelo FP16 de Comfy Org](https://huggingface.co/Comfy-Org/stable-diffusion-1.5).

Los modelos y las dependencias ocupan varios GB. No se guardan en el repositorio.
La prueba de esta versión usa una RTX 3050 Laptop de 4 GB y escenas a 512 × 768,
recortadas y escaladas en el montaje vertical. La calidad depende del modelo elegido;
no equivale a generar video completo con movimiento de personajes.

Si el motor se preparó en `../local-image-engine` respecto del repositorio:

```powershell
./scripts/start_local_visuals.ps1
```

El lanzador escucha solamente en `127.0.0.1:8188`, desactiva nodos personalizados y
activa el modo offline de ComfyUI, que bloquea nodos de servicios asociados.
No instala modelos ni descarga dependencias al arrancar.

Configura `.env`:

```dotenv
VISUAL_MODE="illustrated"
COMFYUI_BASE_URL="http://127.0.0.1:8188"
COMFYUI_CHECKPOINT="v1-5-pruned-emaonly-fp16.safetensors"
```

## Usar el modo visual

En la interfaz elige **Dibujos 2D · ComfyUI local**. En las opciones avanzadas puedes
ajustar el número de escenas y elegir subtítulos discretos, grandes o sin texto.

```sh
uv run python scripts/generate_video.py --tema "Agentes de IA" --guion examples/guion-es.txt --modo illustrated --escenas 4 --subtitulos minimal
```

El plan visual se genera automáticamente. Para una prueba controlada o un storyboard
revisado, proporciona un JSON con una lista `prompts` en inglés:

```sh
uv run python scripts/generate_video.py --tema "Agentes de IA" --guion mi-guion.txt --storyboard examples/storyboard-2d.json --modo illustrated --subtitulos none
```

Las ilustraciones y el plan se guardan en `images/<id>/`, fuera de Git. Para reutilizar
imágenes generadas con otras herramientas, configura `LOCAL_IMAGE_DIR` y usa `--modo images`.
El modo anterior de clips sigue disponible con `--modo stock`.

**Alcance local:** las imágenes y el texto se procesan localmente. La voz actual de
TikTok TTS sigue necesitando internet aunque no requiere membresía. No se presenta
esta versión como un sistema completamente offline. Se puede cambiar el proveedor de voz
en una mejora posterior.

Al cancelar se deja de esperar el resultado y se elimina solo el trabajo propio que
esté pendiente. Si ComfyUI ya estaba dibujando una imagen, puede terminarla; no se envía
una interrupción global que afecte a otros flujos.
