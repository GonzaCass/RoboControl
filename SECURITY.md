# Reportar un problema

Antes de publicar un reporte, quita contraseñas, identificadores del robot, mapas, nombres de redes y backups personales. Un reporte reproducible con el modo demostración es preferible a adjuntar datos del equipo real.

Para fallos que permiten escritura fuera de la biblioteca, ejecución de comandos desde un pack, exposición de credenciales o bypass de huellas SSH, usa el canal privado de seguridad del repositorio cuando esté habilitado. No se define un correo de contacto ficticio en esta versión previa a la publicación.

## Alcance de esta versión

- SSH por contraseña válida; una única credencial elegida por el usuario. No hay cracking ni exploits.
- Huellas de host persistidas en los datos del usuario y rechazo de una huella conocida que cambió.
- Compatibilidad antigua limitada al perfil Z1300 o a la opción experimental explícita. AsyncSSH permite `ssh-rsa`, intercambios DH/SHA1, AES-CBC y HMAC-SHA1 adicionales; no cambia los algoritmos de Paramiko para AC701. La comprobación de huellas se mantiene antes de autenticar.
- Biblioteca de hasta 64 MB y destinos de audio existentes. Reemplazo: WAV PCM de 16 bits, máximo 30 segundos.
- No se instalan actualizaciones, paquetes remotos o firmware.
- Los backups originales se verifican antes de escribir o restaurar.
- Los ZIP no se extraen y sus manifiestos no contienen comandos.
- La aplicación no envía telemetría a terceros. La consulta de estado es local y de solo lectura.
- Si se activa recordar conexión, las contraseñas personalizadas se cifran con Windows DPAPI para el usuario actual; no se guardan en preferencias ni en logs. Olvidar equipo elimina la copia cifrada. En otros sistemas no se persiste la contraseña.
- El volumen solo escribe un control de salida reconocido, con un porcentaje validado y lectura de verificación. No cambia controles de captura, firmware ni archivos internos de Tuya.

Los accesos de fábrica documentados no son secretos personales: AC701 usa `root` / `123` y Z1300 usa `root` / `Bv2018`. La aplicación permite credenciales propias. Conecta únicamente equipos que administras en tu red local; no es una herramienta de gestión de exposición a Internet.
