# RoboControl

**Control local, mapa LiDAR, mantenimiento y voces para aspiradoras robot desde tu PC.** Busca el robot en tu red Wi-Fi, visualiza el mapa en vivo, maneja el robot con el D-Pad o teclas `W A S D` y personaliza sus avisos de voz sin nube ni cuentas externas.

La versión **0.3.0** estrena una interfaz minimalista rediseñada (tema oscuro Grafito y tema claro Perla), navegación simplificada a 4 secciones con íconos, cabecera unificada en píldoras y panel de control con 3 pestañas (*Limpieza · Base · Manual*). Consulta [los detalles de control y su validación](docs/LOCAL_SERVICES.md).

Proyecto independiente de la comunidad; no está afiliado a ningún fabricante ni a Tuya. Distribución lista para Windows 10/11 de 64 bits (`RoboControl.exe`). El código también puede ejecutarse con Python en Linux y macOS.

## Capturas de pantalla

### Mapa en vivo y panel de control (Tema Oscuro / Tema Claro)
![Mapa y Limpieza en tema oscuro](docs/screenshots/map-control.png)

![Mapa y Limpieza en tema claro](docs/screenshots/map-control-light.png)

### Mantenimiento, Voces y Conexión
| Mantenimiento y automatizaciones | Biblioteca de voces |
| --- | --- |
| ![Mantenimiento y repuestos](docs/screenshots/maintenance.png) | ![Biblioteca de sonidos](docs/screenshots/library.png) |

![Pantalla de conexión](docs/screenshots/connect.png)

## Qué hace

- Buscar automáticamente en las redes locales `/24`, mostrar IP, MAC y datos Tuya disponibles y seleccionar un candidato probable cuando no hay ambigüedad. También permite elegir de la lista o ingresar una IP manualmente.
- Reconocer la huella SSH antes de enviar credenciales a un equipo nuevo.
- Leer los archivos con sus nombres originales y mostrar 84 referencias en español para AC701. Las referencias son orientativas y editables, no una transcripción automática del robot conectado.
- Escuchar el sonido actual, el original del backup y un reemplazo antes de instalarlo.
- Probar el audio actual o un reemplazo por el parlante del robot, sin moverlo ni instalar el reemplazo temporal.
- Tema negro por defecto y selector de tema claro. La elección se guarda en este PC.
- Biblioteca compacta con scroll propio y panel fijo: escuchar, probar en el robot, elegir reemplazo y restaurar están juntos, sin pestañas ni scroll en los controles.
- Avisos frecuentes primero, por su función: inicio, regreso a base, atasco, carga, vaciado, encendido, apagado y localización. El mismo orden se usa en la biblioteca, los voicepacks y la revisión de carga, tanto con nombres AC701 como Z1300.
- Convertir WAV, MP3, OGG, FLAC o M4A al formato WAV PCM de 16 bits del archivo de destino, hasta 30 segundos.
- Crear un único backup antes de reemplazar sonidos y conservarlo para restaurar. Una vez guardado, no vuelve a crearse ni se sobrescribe.
- Registrar cambios, restaurar un sonido individual después de varios reemplazos o restaurar todos los modificados.
- Importar y crear packs ZIP con manifiesto, referencias, revisión de destinos y verificación SHA-256.
- Probar otros modelos mediante una ruta de voces configurable. Es experimental: requiere SSH válido, `tar`, `cat`, `chmod` y `mv`, y solo se reemplazan destinos WAV PCM de 16 bits reconocidos.

No se distribuyen grabaciones, voces de personajes, nuestros packs personales ni modelos de IA. La demostración genera tonos con código. La aplicación no prueba diccionarios de credenciales. Si eliges recordar un acceso personalizado en Windows, protege su contraseña con DPAPI para el mismo usuario de Windows.

## Abrir en Windows

Descomprime la distribución completa y abre **`RoboControl.exe`**. Conserva la carpeta `_internal` al lado del ejecutable. No necesitas instalar Python.

1. Conecta el PC y el robot a la misma red.
2. Usa **Buscar en mi red**, o ingresa la IP que aparece en la aplicación del robot.
3. Elige el modelo: AC701 usa el acceso de fábrica conocido `root` / `123`; Z1300 usa `root` / `Bv2018`. Si lo cambiaron, desmarca esa opción e ingresa las credenciales válidas.
4. Reconoce la huella SSH la primera vez y escucha un sonido para identificarlo.
5. Pulsa **Crear backup**. El primer reemplazo también ofrece **Crear backup y continuar**.
6. Elige un audio, escucha el reemplazo y pulsa **Reemplazar sonido**.

La búsqueda muestra la MAC cuando está disponible en la tabla de vecinos del PC, el identificador y producto Tuya si el robot los anuncia y la versión del servidor SSH. Si no hay anuncios Tuya, comprueba los puertos observados en AC701 (22, 6668, 8086 y 12345) como indicio adicional. Estos datos sugieren compatibilidad; no confirman el modelo. Si hay un único candidato más probable, conecta automáticamente con las credenciales elegidas y carga la biblioteca. La primera conexión conserva la comprobación de huella SSH. Si hay dudas, muestra la lista; **Ver equipos encontrados** permite cambiar la selección. No prueba credenciales contra el resto de los equipos.

**“Original” significa el primer backup que hiciste con VozLab**, no una descarga del firmware de fábrica. Si el robot ya tenía voces personalizadas, esas serán sus originales para este programa.

## Último equipo y estado

**Recordar y reconectar automáticamente** guarda el último equipo que conectó correctamente: IP, modelo, usuario y carpeta. Al volver a abrir VozLab, intenta conectarse a ese equipo y mantiene la sesión mientras el programa está abierto. Una comprobación cada 15 segundos detecta cortes e intenta recuperar el acceso. No vuelve a buscar ni prueba credenciales contra otros equipos. Si cambió la IP, escribe la nueva o busca en la red.

La reconexión conserva la comprobación SSH: una huella nueva o cambiada y un rechazo de credenciales detienen el intento automático. **Desconectar** suspende la reconexión durante esa sesión. **Olvidar equipo** elimina los datos recordados y la contraseña protegida; los backups y las huellas de confianza permanecen.

Los accesos de fábrica se reconstruyen desde el perfil. Las contraseñas personalizadas se guardan solo en Windows, cifradas con DPAPI para el usuario y equipo actuales, fuera de `preferences.json`. En otros sistemas se recuerda el equipo y se pide la contraseña al abrir.

El encabezado muestra la última comprobación y el volumen reconocido. En AC701 también recibe el servicio binario **8086**: batería, señal Wi-Fi y código de modo del firmware. Se verifican tamaño, suma de trama, CRC y formato antes de usar los datos; si el servicio no responde, la conexión SSH sigue funcionando. El código de modo se muestra sin traducir mientras su significado no esté confirmado. En otros modelos se usa la batería/carga del kernel cuando están disponibles. No se deducen estados del audio ni de una lectura vieja. No se abre un servidor HTTP ni se usa una cuenta de nube.

**Servicios…** permite consultar los puertos 6668, 8086 y 12345 y ver el proceso que los atiende. En la AC701 probada corresponden a Tuya, visualización y diagnóstico de fábrica. La consulta solo recibe datos; no envía órdenes de movimiento ni pruebas de fábrica. Consulta [los servicios y el formato identificado](docs/LOCAL_SERVICES.md).

## Volumen de las voces

**Volumen…** consulta y ajusta únicamente un control de salida reconocido, y verifica su lectura después. En AC701 usa `LINEOUT volume`; los perfiles restantes solo admiten `Master` o `Speaker` con capacidad explícita de reproducción. Si no encuentra un control compatible, no cambia otros mezcladores. El firmware puede volver a ajustar el volumen después; no se modifica su configuración persistente.

**Voces más fuertes…** permite aumentar +3, +6, +9 o +12 dB un sonido o todos los WAV compatibles, con **+12 dB predeterminado**. Para un sonido prepara un reemplazo que puedes escuchar y probar antes de instalar. Para todos muestra la cantidad antes de aplicar y exige backup. El limitador reduce saturación; aumentos grandes pueden comprimir la dinámica. Repetir el aumento sobre un archivo ya aumentado acumula el cambio.

Todos los packs se prueban y cargan con **+12 dB predeterminado**. En **Voicepacks → Nivel** puedes cambiarlo: la escucha en PC, la prueba temporal en el robot y la revisión de carga usan esa elección. **Volumen de los archivos** también permite modificarla antes de instalar. Los archivos elegidos individualmente reciben +12 dB al prepararlos. La amplificación no modifica tono ni velocidad; la reproducción de un sonido ya instalado permite oír su nivel real, sin volver a amplificarlo. Los ZIP de origen y el backup no se modifican. En la AC701 de desarrollo, la app y la salida digital ya estaban en 100%; la salida analógica se ajustó de 97% a 100%.

## Backup y restauración

Las copias se guardan por huella SSH, dirección de hardware cuando Linux la expone y carpeta de voces, no por IP. Un cambio de dirección por DHCP no rompe el vínculo con los originales. La dirección de hardware distingue equipos que reutilizan una misma clave SSH de fábrica. La carpeta de datos se puede abrir desde **Backup**.

- Windows: `%LOCALAPPDATA%\VozLab`
- Linux: `$XDG_DATA_HOME/vozlab` o `~/.local/share/vozlab`
- macOS: `~/Library/Application Support/VozLab`

Los originales se guardan por contenido y se verifican antes de restaurarlos. Cada reemplazo compara el archivo remoto con el leído, transfiere a un temporal, verifica y renombra. Una operación de varios audios intenta recuperar los archivos anteriores si falla. Si se pierde la conexión durante la recuperación, la interfaz informa qué archivos requieren revisión; no promete una recuperación que no pudo verificar.

**Restaurar backup** recupera solo el archivo seleccionado. **Restaurar todos los sonidos** recupera los que difieren del primer backup. También puedes exportar el original a ZIP: incluye `backup.json` y `audio/`; para una recuperación manual, usa los destinos y permisos de ese manifiesto. Conserva ese ZIP fuera de la carpeta de datos. Hacer otro clic en Crear backup no genera otra copia ni cambia los originales, incluso después de reemplazar o restaurar sonidos.

## Packs

El formato público es **VozLab Voice Pack v1**: ZIP con `manifest.json` y archivos WAV PCM de 16 bits en `audio/`. No es un paquete OTA de Tuya ni un instalador de Dreame/Roborock.

El programa puede crear packs desde los sonidos que selecciones. Al importar, muestra una revisión donde puedes asignar cada audio a un destino existente u omitirlo. Convierte el formato de muestreo si hace falta y exige backup antes de escribir.

Consulta [el formato y sus límites](docs/PACK_FORMAT.md). Se incluye un manifiesto de ejemplo, sin grabaciones. Los packs personales usados durante el desarrollo no forman parte del repositorio.

## Voicepacks junto al programa

Coloca tus archivos `*.vozlab.zip` dentro de `voicepacks`, junto a `RoboControl.exe`. Abre **Packs de Voces** en la barra lateral: se detectan al abrir la ventana y **Actualizar** vuelve a buscar. **Abrir carpeta** lleva directamente a esa ubicación. Con Python se usa `voicepacks` en la raíz del proyecto.

Puedes elegir un pack y escuchar cualquier audio en el PC sin conectar el robot. **Probar en robot** adapta y reproduce temporalmente el audio seleccionado, sin instalarlo. **Cargar en aspiradora** abre la revisión de destinos y exige el backup antes de aplicar. Los ZIP dañados se muestran con su error y no impiden usar los otros packs.

El constructor conserva esta carpeta al actualizar el ejecutable. El código y la distribución pública incluyen la carpeta vacía; los packs personales no se agregan al ZIP público.

## Gadnic Z1300

El perfil **Gadnic Z1300** usa `/usr/default` y activa compatibilidad con servidores que solo ofrecen la firma antigua `ssh-rsa`. Esta conexión usa AsyncSSH; AC701 conserva el transporte moderno de Paramiko. Ambos comprueban la huella antes de enviar la contraseña y rechazan cambios de una huella conocida. La carpeta se lee sin subdirectorios, enlaces ni archivos de configuración.

El catálogo de referencia tiene 63 audios. Al cargar un pack de AC701, 31 audios de origen se asignan a 32 destinos Z1300: el aviso de localización tiene dos destinos. Los otros 31 archivos del robot se conservan. El orden del ZIP no interviene. Un pack nativo Z1300 conserva sus nombres y tiene prioridad si también contiene equivalencias AC701.

La revisión muestra los destinos y sus referencias antes de escribir. Las equivalencias son orientativas, obtenidas del catálogo aportado; no se comprobaron todos los eventos del firmware. Solo se usan archivos presentes en el robot conectado y cada reemplazo se convierte al formato real de su destino. El catálogo incluye WAV estéreo de 11025 Hz y mono de 16000 Hz; no se impone un formato único.

La conexión, el reconocimiento de huellas y los reemplazos se probaron contra un servidor local que ofrece exclusivamente `ssh-rsa`. La importación de los 32 destinos se comprobó desde la interfaz con una biblioteca simulada. **Todavía no se probó con una Z1300 física**, que no estaba disponible en la red de desarrollo.

## Otros modelos

Elige **Otro modelo · experimental**, ingresa usuario/contraseña y la ruta absoluta de la biblioteca. Puedes activar **Compatibilidad SSH antigua (ssh-rsa)** si el servidor lo requiere. El programa lee archivos de esa carpeta, sin recorrer subcarpetas ni seguir enlaces simbólicos del archivo TAR.

Tener el puerto 22 abierto no confirma compatibilidad. Esta versión no desbloquea dispositivos, no flashea firmware, no cambia contraseñas, no mueve el robot y no reinicia sus servicios. MP3/OGG existentes se pueden respaldar y escuchar, pero no reemplazar desde esta versión. Las bibliotecas se limitan a 64 MB.

## Prueba por el parlante

**Probar actual en el robot** usa `aplay` con el archivo seleccionado. **Probar reemplazo en el robot** sube una copia verificada a `/tmp`, la reproduce y la elimina. La biblioteca de voces queda igual.

La prueba revisa si la salida ALSA ya está ocupada y usa un bloqueo temporal para evitar dos pruebas simultáneas de VozLab. No detiene servicios ni modifica controles de volumen o mezcladores. El firmware podría iniciar otro aviso después de la comprobación: ese control es preventivo, no un bloqueo global del audio del sistema.

Se comprobó la reproducción en una AC701 y el propietario confirmó que se oyó. En otros modelos es experimental y requiere `aplay`, la salida ALSA configurada y un directorio `/tmp` escribible. Si no se oye, revisa el volumen de salida con **Volumen…** o en la app del equipo. La reproducción no cambia mezcladores por su cuenta.

## Ejecutar desde el código

Python 3.11 o posterior:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe run.py

# Modo demostración; no contacta robots:
.\.venv\Scripts\python.exe run.py --demo

# Datos separados para pruebas:
.\.venv\Scripts\python.exe run.py --demo --data-dir ./userdata/demo

# Tests (usan equipos simulados, nunca tu aspiradora):
.\.venv\Scripts\python.exe -m pytest -q
```

En Linux/macOS usa `python3` y `.venv/bin/python`.

## Generar el ejecutable

```powershell
.\.venv\Scripts\python.exe tools/build_release.py
.\.venv\Scripts\python.exe tools/collect_notices.py
```

El resultado queda en `dist/RoboControl/`. PyInstaller incluye FFmpeg para conversión local y los componentes Qt utilizados. Revisa [las dependencias y sus licencias](THIRD_PARTY.md) antes de redistribuir un binario. El código propio se publica bajo MIT.

## Estado de verificación

Los tests cubren originales inmutables, reemplazos sucesivos, restauración, cambios externos, fallo de un pack después de escribir, recuperación incompleta, integridad de copias, ZIP no confiables, formatos, streaming SSH, reproducción y el flujo de la interfaz en demostración. El backend de lectura y ambas pruebas por el parlante se comprobaron con una AC701 con firmware 2.6.117 y OpenSSH 8.1. También se completó una prueba automatizada de importación desde la interfaz contra la AC701 real: revisión de 84 destinos, backup, aplicación y nueva lectura por SSH para verificar los 84 hashes. Los tests de recuperación ante fallos usan equipos simulados. La telemetría AC701 y sus límites se describen en docs/LOCAL_SERVICES.md. No hay comprobación automática de actualizaciones.

## Desarrollo y referencias

- [Arquitectura](docs/ARCHITECTURE.md)
- [Reporte de problemas](SECURITY.md)
- [Qt for Python](https://doc.qt.io/qtforpython-6/)
- [Paramiko](https://docs.paramiko.org/en/stable/)
- [AsyncSSH](https://asyncssh.readthedocs.io/)
- [TinyTuya](https://github.com/jasonacox/tinytuya)

La estructura visual se trabajó con la guía [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill): estados claros, controles nativos, foco visible y operaciones de red fuera del hilo de interfaz. La aplicación no ejecuta ni instala skills o plugins en los equipos de los usuarios.
