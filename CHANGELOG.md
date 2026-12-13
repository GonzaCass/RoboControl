# Cambios

## 0.2.0

- Conserva la nueva interfaz RoboControl con mapa y módulos de control.
- Corrige el envío AC701: transferencia binaria por SSH sin depender de `base64`, comprobación del auxiliar y errores de entrega visibles.
- Corrige cabeceras y receptores IPC según el despachador del firmware 2.6.117: ruedas, misiones y succión usan mensajes distintos.
- Control manual breve con coordinación Tuya de navegación y carga, detención al finalizar o fallar y cancelación desde Detener. Se confirmó avance desde la base, pero sigue pendiente impedir el retorno automático posterior del firmware.
- Teclas W/A/S/D en Mapa y Limpieza, Espacio para detener, detención al soltar o perder foco y sin activar movimiento al escribir en campos o usar otra ventana.
- Referencia de teclas, botón resaltado mientras se presiona y texto «Presionando W · Adelante». El auxiliar remoto limita cada impulso de ruedas a 500 ms y envía su propia detención.
- Paleta negra neutra con acento ámbar; funciones de control «En prueba» y etiquetas «Sin soporte» para agua, estación y ajustes pendientes. Los botones deshabilitados no conservan el color del estado seleccionado.
- Detener misión visible y disponible durante una operación. No se repiten órdenes por otro transporte ante un fallo.
- Ajustes, agua, estación, guardado de mapa y reinicio de consumibles quedan disponibles en Demo y deshabilitados en equipos reales hasta validar sus órdenes. Los datos ausentes no se sustituyen por porcentajes ficticios.
- El código de modo real se muestra sin atribuirle una actividad no confirmada. Los mensajes distinguen envío de una orden y ejecución física.
- Una sola carpeta de instalación: `dist/RoboControl`; la compilación ya no crea otra copia en `dist/VozLab`. Conserva los packs junto al ejecutable.

Validación: pruebas automáticas sin motores ni parlante, y transferencia del auxiliar a un receptor IPC temporal aislado. Una prueba anterior confirmó avance físico, pero también produjo efectos secundarios con las órdenes antiguas. La versión final elimina esas órdenes; la verificación física de su nuevo control manual y detención queda pendiente. La entrega IPC no confirma movimiento.

## 0.1.0

- Conexión SSH por IP y búsqueda de candidatos en la red local.
- Perfil AC701 y perfil experimental con carpeta configurable.
- Biblioteca con referencias en español editables y controles claros: Reproducir en robot, Elegir nuevo sonido, Escuchar archivo y Reemplazar sonido.
- Conversión de audio y reemplazo individual con backup previo.
- Backup único conservado, restauración individual e historial; no se ofrecen nuevos backups sobre audios modificados.
- Packs ZIP v1 con revisión de destinos y verificación de integridad.
- Prueba de audio actual o temporal por el parlante del robot con aplay.
- Tema negro predeterminado, tema claro opcional y preferencia persistente.
- Búsqueda automática en las redes del PC, identificación por MAC/Tuya/servicios y selección de candidato probable con lista alternativa.
- Desplegables con lista uniforme, navegación por teclado y sin cambios accidentales por la rueda del mouse.
- Paleta grafito/azul, biblioteca compacta y panel fijo con escucha y reemplazo juntos, sin pestañas; solo la lista de sonidos tiene scroll.
- Conexión automática al único candidato más probable tras la búsqueda, con las credenciales elegidas y comprobación de huella SSH.
- Importación de packs probada desde la interfaz, incluyendo revisión, backup y aplicación; error claro para ZIP antiguos que no usan el formato VozLab.
- Biblioteca de voicepacks junto al ejecutable, escucha sin conexión, prueba temporal en el robot y carga con revisión y backup.
- La actualización conserva los packs personales y el ZIP público los excluye.
- Perfil Z1300: acceso de fábrica, carpeta `/usr/default` y conexión compatible con `ssh-rsa`, conservando la comprobación de huellas.
- Catálogo Z1300 de 63 referencias y adaptación de packs AC701 a 32 destinos compatibles; los otros 31 audios se conservan. Conversión al formato real de cada destino.
- Último equipo recordado, reconexión automática y contraseñas personalizadas protegidas con Windows DPAPI; sin relajar huellas SSH.
- Estado de conexión cada 15 segundos. AC701 obtiene batería, Wi-Fi y código de modo mediante recepción pasiva de 8086; los modos no confirmados no se traducen a acciones. Otros modelos usan batería/carga del kernel si existe.
- Pantalla Servicios con los puertos 6668, 8086 y 12345 y sus procesos. No se envían comandos a diagnóstico/fábrica.
- Control de salida reconocido y verificado; aumento de nivel por archivo, todos los sonidos o importación de un pack, con limitador y backup.
- Avisos frecuentes al principio en biblioteca, voicepacks y revisión de carga. Prioridad por función, independiente del idioma del archivo o del diálogo del personaje; AC701 y Z1300.
- +12 dB predeterminado en nuevos audios y packs. La escucha del pack en PC y robot usa el mismo nivel que la instalación; se puede elegir Original para conservarlo.
- Ejecutable Windows x64, demostración sin grabaciones y 83 tests. Z1300 comprobada con servidor SSH y biblioteca locales simulados; pendiente de prueba física.

Verificado en AC701: lectura de 84 WAV, descubrimiento por red y reproducción del audio instalado y de una prueba temporal. La reproducción fue confirmada por el propietario. Se comprobó la importación desde la interfaz contra el equipo real: revisión, backup y aplicación de 84 audios, con nueva lectura y verificación de los 84 hashes. La recuperación ante fallos se verifica con equipos simulados; los demás modelos siguen siendo experimentales.
