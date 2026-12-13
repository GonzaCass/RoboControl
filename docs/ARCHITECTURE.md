# Arquitectura

Python + Qt Widgets (PySide6). Interfaz de escritorio; no hay servidor HTTP local ni cuentas remotas. Las tareas de red, conversión y copias se ejecutan en trabajadores QThread, con una operación activa por ventana. Un QLockFile evita dos instancias escribiendo el mismo almacenamiento local.

- `models.py`: identidad por huella SSH + dirección de hardware disponible + ruta de voces, objetos de audio y validaciones.
- `remote.py`: transporte SSH con claves reconocidas, lectura TAR limitada y escritura verificada a un temporal en la misma carpeta. No usa SFTP, que no está disponible en algunas AC701. Espera EOF de stdout aunque el servidor envíe antes el estado de salida.
- `legacy_remote.py`: AsyncSSH en un bucle de eventos dedicado para Z1300 y compatibilidad experimental explícita. Conserva el archivo de huellas compartido, los límites de transferencia y las escrituras del backend común. La lectura filtra audios antes de transferir `/usr/default`, sin configuraciones ni subcarpetas.
- `profiles.py`: rutas, accesos de fábrica y selección del transporte por modelo. Paramiko 5 no implementa firmas RSA/SHA1; añadir una preferencia no basta para habilitarlas.
- `session.py`: última conexión correcta y contraseña personalizada cifrada con DPAPI en Windows. El primer reconocimiento de una huella sigue siendo manual; la reconexión no aprueba claves nuevas.
- `device_state.py`: consulta de estado cada 15 segundos, batería de power_supply si existe, telemetría 8086 en AC701 y salida ALSA reconocida. Despacha órdenes AC701 por IPC con transferencia binaria SSH, verificación del auxiliar y propagación de errores. El movimiento manual tiene cancelación y detención en `finally`; las órdenes no validadas se rechazan antes de escribir. El volumen se ajusta solo a petición del usuario.
- `display_protocol.py`: recepción pasiva y acotada de `node_display` en TCP 8086, suma de trama y CRC, ensamblado y extracción de batería/RSSI/modo y mapa en memoria. Construye los datagramas IPC y el auxiliar ARM; conserva constructores TCP para pruebas del formato, sin usarlos como alternativa automática de control.
- `service_info.py`: inventario manual de los tres servicios adicionales. Identifica procesos con netstat por SSH y solo recibe al abrir TCP. El puerto de diagnóstico no se usa para ejecutar pruebas.
- `catalogues.py` y `assets/z1300.json`: referencias públicas y equivalencias semánticas AC701 → Z1300. Adaptan por nombre, respetan destinos nativos y omiten archivos ausentes o no compatibles. El catálogo publicado no contiene grabaciones, hashes de packs personales ni historial del robot.
- `discovery.py`: anuncios Tuya y búsqueda TCP de SSH en una red local acotada. No autentica equipos durante la búsqueda.
- `storage.py`: blobs por SHA-256, estado JSON escrito por reemplazo atómico, originales que nunca se sobrescriben, instantáneas e historial. No persiste contraseñas.
- `service.py`: control de backup, verificación de cambios externos, transacciones de múltiples archivos y recuperación. Los archivos no tienen una transacción remota global: se registra el comienzo, se verifica cada escritura y se intenta rollback ante fallo.
- `audio.py`: conversión con un FFmpeg local. Solo admite destinos WAV PCM de 16 bits. El ejecutable de conversión se inicia sin consola en Windows.
- `packs.py`: ZIP y manifiesto v1. Lee entradas en memoria y verifica límites y hashes, sin extraer rutas de terceros.
- `ui.py`: conexión, tabla de voces, reproducción, referencias editables, copias, historial y packs.
- `demo.py`: equipo simulado con tonos generados. No hay grabaciones ni voces compartidas.

## Estructura local

```text
VozLab/
├── known_hosts
├── preferences.json              # tema y último equipo; sin contraseñas
├── connection.secret             # opcional, contraseña cifrada con Windows DPAPI
├── vozlab.lock
├── cache/                         # copias temporales para escuchar en el PC
└── devices/<id-de-huella-y-ruta>/
    ├── state.json                 # originales, etiquetas, historial e instantáneas
    └── blobs/<sha256>             # datos inmutables comprobados
```

Las rutas locales no dependen de nombres de archivo remotos: nombres chinos, espacios o comillas no se convierten en rutas del PC. Los comandos remotos usan comillas de shell, nombres validados y una carpeta absoluta específica. No se ejecutan comandos procedentes de manifiestos.

## Recuperación y límites

Se guarda el audio anterior antes de escribir. Una sustitución usa `cat` a un temporal, verifica su contenido, comprueba de nuevo el destino, conserva permisos y usa `mv` dentro de la carpeta. Una falla después del commit intenta restaurar tanto los archivos completados como el archivo cuya confirmación quedó incierta. Una desconexión durante esa recuperación se muestra como incompleta; el backup sigue local.

El control de cambios externos reduce sobrescrituras accidentales; no es un bloqueo contra procesos del firmware ni otros clientes SSH. Un corte eléctrico o de red puede requerir recuperación manual. El programa no detiene los servicios del robot para obtener un bloqueo global.

El perfil experimental no garantiza compatibilidad con otras marcas. Las rutas sensibles del sistema están rechazadas y solo se escriben destinos de audio existentes en la biblioteca seleccionada.

## Reproducción en el robot

`SSHRemote.play_audio` solo invoca `aplay`. Un aviso actual se reproduce desde su ruta. Un reemplazo todavía no instalado se transfiere a un WAV temporal en `/tmp`, se verifica y se elimina al terminar. Un directorio de bloqueo evita pruebas simultáneas y un `trap` lo libera. La comprobación de estado de `/proc/asound` evita empezar una prueba sobre una salida ocupada; no evita que el firmware inicie audio luego. No se llaman mezcladores, reinicios, procesos de movimiento ni comandos para matar servicios.
