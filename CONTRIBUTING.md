# Contribuir a Money X Printer

Todas las mejoras deben enviarse mediante pull request para aprobación del propietario.
Trabaja en una rama propia, conserva la licencia MIT y la atribución al proyecto original,
y no hagas push de cambios de implementación directamente a `main`.

Antes de abrir un PR:

```sh
uv run python -m compileall Backend scripts
uv run pytest
node --check Frontend/app.js
git diff --check
```

Para cambios de interfaz, revisa el formulario en el navegador, sus opciones avanzadas,
el estado final de generación y la consola. Documenta lo probado y cualquier limitación.
No subas claves, modelos, bases de datos locales, entornos virtuales ni videos generados.
