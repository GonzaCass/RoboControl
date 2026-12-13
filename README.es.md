# RoboControl

<p align="center">
  <a href="README.md">🇬🇧 English</a> &nbsp;·&nbsp; <strong>🇪🇸 Español</strong>
</p>

**Control local, mapa LiDAR, mantenimiento y voces para aspiradoras robot desde tu PC.** Busca el robot en tu red Wi-Fi, visualiza el mapa en vivo, maneja el robot con el D-Pad o teclas `W A S D` y personaliza sus avisos de voz sin nube ni cuentas externas.

La versión **0.4.0** suma actualizaciones automáticas con verificación SHA-256 desde GitHub Releases, sobre la interfaz minimalista rediseñada (tema oscuro Grafito y tema claro Perla), navegación simplificada a 4 secciones con íconos, cabecera unificada en píldoras y panel de control con 3 pestañas (*Limpieza · Base · Manual*). Consulta [los detalles de control y su validación](docs/LOCAL_SERVICES.md).

Proyecto independiente de la comunidad; no está afiliado a ningún fabricante ni a Tuya. Distribución lista para Windows 10/11 de 64 bits (`RoboControl.exe`). El código también puede ejecutarse con Python en Linux y macOS.

---

## Capturas de pantalla

### Mapa en vivo y panel de control (Tema Oscuro / Tema Claro)
![Mapa y Limpieza en tema oscuro](docs/screenshots/map-control.png)

![Mapa y Limpieza en tema claro](docs/screenshots/map-control-light.png)

### Mantenimiento, Voces y Conexión
| Mantenimiento y automatizaciones | Biblioteca de voces |
| --- | --- |
| ![Mantenimiento y repuestos](docs/screenshots/maintenance.png) | ![Biblioteca de sonidos](docs/screenshots/library.png) |

![Pantalla de conexión](docs/screenshots/connect.png)

---

## Qué hace

- **Detección automática en red local (`/24`)**: muestra IP, MAC y anuncios Tuya disponibles, y comprueba la huella SSH antes de enviar credenciales.
- **Mapa LiDAR 2D en vivo**: muestra ambientes, recorrido, alfombras, base de carga y envío a un punto haciendo clic en el mapa (puerto TCP `8086`).
- **Conducción manual (`W A S D` + Espacio)**: maneja el robot directamente desde el D-Pad en pantalla o con el teclado.
- **Mantenimiento y estación base**: consulta el desgaste de cepillos, filtro HEPA, paños, bolsa y solución limpiadora, además de automatizaciones del robot.
- **Personalización de voces y VoicePacks**:
  - Escucha el sonido actual, el backup original o un reemplazo en el PC o directamente por el parlante del robot (`aplay`).
  - Convierte WAV, MP3, OGG, FLAC o M4A al formato WAV PCM de 16 bits exacto de cada destino (hasta 30 s) con aumento opcional de volumen (`+3` a `+12 dB` con limitador).
  - Crea un único backup inmutable verificado por SHA-256 antes del primer cambio, con restauración individual o completa y exportación a ZIP.
  - Importa y crea packs `*.vozlab.zip` (colócalos en la carpeta `voicepacks/` junto a `RoboControl.exe`).
- **Genérico y extensible**: perfiles listos para series AC701 y Z1300 (incluyendo compatibilidad `ssh-rsa` antigua) más un modo experimental para otros modelos con acceso SSH.

No se distribuyen grabaciones, voces de personajes ni modelos de IA. El modo demostración genera tonos sintéticos y un mapa LiDAR simulado.

---

## Abrir en Windows

1. Descarga **`RoboControl-0.3.0-Windows-x64.zip`** desde [Releases](https://github.com/GonzaCass/RoboControl/releases).
2. Descomprime la carpeta completa (conserva `_internal` junto al ejecutable) y abre **`RoboControl.exe`**. No necesitas instalar Python.
3. Pulsa **Buscar en mi red** (o escribe la IP local del robot) y conecta por SSH confirmando la huella la primera vez.
4. Usa **Mapa y Limpieza** para controlar el robot o **Voces y Audio** para respaldar y personalizar los avisos.

---

## Ejecutar desde el código

Requiere Python 3.11 o posterior:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py

# Modo demostración (tonos y mapa simulados, sin conectar un robot):
.\.venv\Scripts\python.exe run.py --demo

# Ejecutar pruebas automatizadas:
.\.venv\Scripts\python.exe -m pytest -q
```

En Linux/macOS usa `python3` y `.venv/bin/python`.

## Generar el ejecutable

```powershell
.\.venv\Scripts\python.exe tools/build_release.py
.\.venv\Scripts\python.exe tools/package_release.py
```

El resultado queda en `dist/RoboControl/RoboControl.exe`.

## Documentación y licencia

- [English version (README.md)](README.md)
- [Arquitectura](docs/ARCHITECTURE.md) · [Servicios locales y protocolo](docs/LOCAL_SERVICES.md) · [Formato de packs](docs/PACK_FORMAT.md)
- [Seguridad](SECURITY.md) · [Licencias de terceros](THIRD_PARTY.md) · [Licencia MIT](LICENSE)
