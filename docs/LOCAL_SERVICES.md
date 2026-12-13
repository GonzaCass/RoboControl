# Servicios locales de la AC701

Identificados en una Gadnic AC701 con firmware 2.6.117 mediante los procesos que escuchan y la recepción de datos. No se verificaron estos protocolos en Z1300.

| Puerto TCP | Proceso observado | Uso en VozLab |
|---|---|---|
| 6668 | `node_tuya` | Servicio Tuya LAN identificado. Sin integración de estado por este puerto. |
| 8086 | `node_display` | Recepción de batería, RSSI Wi-Fi y código de modo. No es una API HTTP. |
| 12345 | `node_check2` | Diagnóstico/fábrica identificado. Sin enviar comandos ni activar pruebas. |

## Telemetría 8086

El servidor envía datos al conectar. La consulta de estado y mapa no escribe en el socket. La recepción está limitada por tiempo y tamaño; el mapa se mantiene en memoria para mostrarlo, sin guardar las tramas recibidas. El reloj mostrado es el del PC al consultar, no la fecha interna del robot.

Las tramas tienen una cabecera little-endian `<BIIH>`: tipo, tamaño total, desplazamiento y tamaño de fragmento. Luego vienen el fragmento y una suma de 16 bits, calculada sobre tipo + total + desplazamiento + tamaño + bytes del fragmento. Se exige orden y continuidad de fragmentos.

El tipo 13 contiene el bloque de visualización. El receptor admite hasta 1 MiB por mensaje y fragmentos de hasta 0xFC00 bytes. Solo decodifica el formato observado: marcador 0x0500 en 0x4A y resolución de mapa 0.04 en 0x6C. Los demás formatos se rechazan sin mostrar valores estimados.

| Desplazamiento del bloque | Campo |
|---|---|
| 0x00 | CRC de 32 bits del contenido desde 0x04 |
| 0x04 | Tamaño del bloque |
| 0x48 | RSSI Wi-Fi, entero con signo de 16 bits |
| 0x4C, bits 0–5 | Código de modo del firmware, sin equivalencia humana confirmada |
| 0x50, bits 0–6 | Porcentaje de batería, validado entre 0 y 100 |

El CRC usa polinomio 0x04C11DB7, inicio 0xFFFFFFFF, desplazamiento hacia la izquierda y tabla indexada con inversión de bits por byte; no lleva XOR final. El vector `123456789` produce 0x5A747C2B en esta variante. La suma y el CRC verifican integridad del formato, no autentican el servicio. La comprobación de huella SSH continúa protegiendo el acceso y las escrituras de voces por SSH.

Se comprobaron en la AC701 batería 100%, RSSI −31 dBm y modo 28. Ese modo no se etiqueta como limpiando, cargando o en reposo porque aún no se confirmó su significado. Si 8086 falla, el encabezado conserva el estado SSH y señala la ausencia de telemetría; no interpreta ese fallo como pérdida de la sesión SSH.

## Órdenes AC701 por SSH e IPC

RoboControl no usa una escritura TCP 8086 como confirmación ni como segundo intento automático. El despacho de control usa sockets locales del firmware, mediante un auxiliar ARM transferido por la entrada estándar SSH y verificado antes de ejecutarse. No requiere `base64` en la aspiradora. Los errores del envío y el código de salida se propagan a la interfaz; los archivos temporales propios se eliminan al terminar.

Los destinos siguientes se identificaron en el despachador nativo del firmware 2.6.117. No son puertos TCP y no se exponen en la red.

| Socket local | Mensaje | Función |
|---|---|---|
| `/tmp/uds40601` | 14001–14005 | Detener ruedas, girar, avanzar y retroceder |
| `/tmp/uds40602` | 15002 | Misiones: limpieza, bordes, mapa, base, pausa, reanudar, detener e ir a un punto |
| `/tmp/uds40605` | 15004 | Nivel de succión |

La cabecera es `<IIi>`: identificador, descriptor y valor principal. El descriptor no equivale al número de palabras del paquete. Los vectores de ruedas ocupan 20 bytes; las misiones, 24; la succión, 21. Ir a un punto usa descriptor 3; los demás usan 1. Las pruebas incluyen estos vectores exactos.

El control manual del servicio Tuya coordina ruedas con navegación y carga: las funciones del firmware `remote.cpp` y los auxiliares en 0x621A0 y 0x62244 envían mensajes 16007 a `/tmp/uds40702` y `/tmp/uds40707`. El despachador de pantalla omite esa coordinación; copiar solo sus órdenes de ruedas no permitió salir de la base. La detención Tuya usa valor principal 0, descriptor 3 y paquete de 24 bytes para 14001; después libera navegación y carga con valor −1, descriptor 1 y paquetes de 16 bytes. El programa limita el avance y manda detención en `finally`, incluso si falla.

Se confirmó avance físico desde la base con la coordinación Tuya. Sin embargo, el robot después reconoce el lugar y retorna a cargar: el registro muestra recuperación `crash_break_charge` y una nueva misión 7. Ese comportamiento sigue pendiente de corregir; la entrega IPC y una orden de ruedas detenidas no garantizan que no arranque una misión posterior. La interfaz identifica el movimiento como «En prueba» y avisa del retorno desde la base. Estación, agua, ajustes, consumibles y guardado del mapa siguen deshabilitados en equipos reales; Demo permite probar la interfaz.

La configuración observada de `node_tuya` no incluye `-rccc`: la función nativa usa indicador de ruedas 0 en ese modo, frente al 1 fijo de `node_display`. La versión actual usa ese indicador y un auxiliar que envía el avance y su detención de 500 ms en el mismo proceso remoto. El receptor aislado `/tmp/uds65001` recibió ambos paquetes exactos con un intervalo medido de aproximadamente 0,6 s, sin dirigirlos a motores. Este último ajuste aún no se probó físicamente; no se considera resuelto el retorno a cargar. Al terminar o fallar se libera también navegación y carga, para evitar dejar el LiDAR activado. El propietario confirmó que esa liberación detuvo el LiDAR.
