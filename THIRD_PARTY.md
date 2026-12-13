# Componentes de terceros

El código propio de VozLab usa MIT. Las dependencias conservan sus licencias; la licencia del programa no sustituye las de Qt, FFmpeg o las bibliotecas incluidas.

| Componente | Uso | Referencia |
|---|---|---|
| PySide6 / Qt | Interfaz y reproducción de audio | [Qt for Python licensing](https://doc.qt.io/qtforpython-6/licenses.html) |
| Paramiko | SSH | [Repositorio y licencia](https://github.com/paramiko/paramiko) |
| AsyncSSH | SSH compatible con servidores antiguos; EPL-2.0 | [Repositorio y licencia](https://github.com/ronf/asyncssh) |
| TinyTuya | Descubrimiento local, sin claves de nube | [Repositorio y licencia](https://github.com/jasonacox/tinytuya) |
| imageio-ffmpeg | Localización del binario FFmpeg | [Repositorio y compilación de binarios](https://github.com/imageio/imageio-ffmpeg) |
| FFmpeg | Conversión de audio, proceso separado | [Licencias y código fuente](https://ffmpeg.org/legal.html) |
| psutil | Interfaces de red locales | [Repositorio y licencia](https://github.com/giampaolo/psutil) |
| PyInstaller | Empaquetado | [Licencia y excepción del bootloader](https://pyinstaller.org/en/stable/license.html) |

`tools/collect_notices.py` copia los textos de licencia disponibles de las distribuciones instaladas a `dist/VozLab/THIRD_PARTY_LICENSES`, e incluye la salida de `ffmpeg -L` y `ffmpeg -version`. La configuración y licencia de FFmpeg dependen del binario concreto de la rueda usada; el script registra ambas para que puedan revisarse antes de publicar una distribución.

Las versiones exactas de una compilación se guardan en `requirements-build-lock.txt`. Los fuentes propios se entregan junto al binario y el proceso de empaquetado permanece en `VozLab.spec`. No se incluyen grabaciones ni packs de personajes.
