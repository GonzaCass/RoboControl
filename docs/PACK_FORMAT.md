# VozLab Voice Pack v1

Un ZIP autocontenido, sin instaladores ni scripts:

```text
mi-pack.vozlab.zip
├── manifest.json
└── audio/
    ├── 0000.wav
    └── 0001.wav
```

Ejemplo de manifiesto (la huella debe calcularse sobre el WAV real; aquí es un marcador):

```json
{
  "schema_version": 1,
  "kind": "vozlab-voice-pack",
  "name": "Mis voces",
  "compatible_models": ["gadnic-ac701"],
  "files": [
    {
      "target": "充电中.wav",
      "file": "audio/0000.wav",
      "label": "Cargando batería",
      "sha256": "REEMPLAZAR_POR_64_CARACTERES_HEXADECIMALES"
    }
  ]
}
```

- `target`: nombre exacto del archivo del robot, con su extensión. Se conserva Unicode. No admite rutas, separadores ni caracteres de control.
- `file`: ruta interna relativa dentro de `audio/`. No se extrae el ZIP al sistema de archivos.
- `label`: referencia opcional de hasta 160 caracteres. No se interpreta como código ni HTML.
- `sha256`: obligatorio. `hashlib.sha256(datos_del_wav).hexdigest()`.
- `compatible_models`: informativo. Si no coincide con el perfil conectado, la interfaz lo indica y pide revisar los destinos; no prueba comandos específicos de otros fabricantes.

## Audio

WAV PCM firmado de 16 bits, mono o estéreo, de hasta 30 segundos. Para AC701 se recomienda **11025 Hz, mono, PCM 16 bits**. La aplicación adapta frecuencia y canales al archivo de destino reconocido antes de escribir. No renombres un MP3 como `.wav`: conviértelo.

Límites: 1000 sonidos, 12 MB por sonido, 128 MB de ZIP y de tamaño total descomprimido. Se rechazan rutas fuera del archivo, enlaces simbólicos, archivos cifrados, rutas duplicadas y huellas incorrectas. No se aceptan dos entradas apuntando al mismo destino.

**Crear pack** produce este formato automáticamente y permite seleccionar qué sonidos incluir. El importador también permite omitir o reasignar destinos sin editar el ZIP a mano.

VozLab prueba y carga packs con +12 dB predeterminado y un limitador. El selector de nivel permite elegir Original para desactivar ese aumento si el pack ya viene amplificado. El ZIP y sus hashes se validan antes de convertir; el nivel elegido se aplica a la copia que se prueba o instala. Los avisos frecuentes aparecen primero por función, sin depender del orden de las entradas del ZIP.

## Adaptación a Z1300

Un pack nativo usa `compatible_models: ["gadnic-z1300"]` y destinos como `charging.wav`, sin el prefijo `/usr/default/`. Al cargar un pack AC701 con el perfil Z1300, el catálogo incluido traduce los nombres chinos a los destinos existentes con equivalencia conocida. No usa el número de `audio/0000.wav`: ese nombre interno puede variar entre packs.

El catálogo permite 32 destinos a partir de 31 avisos AC701; los archivos sin equivalencia quedan intactos. El aviso de localización se asigna a dos destinos. Si el pack incluye un destino Z1300 explícito, tiene prioridad sobre la equivalencia AC701. La revisión permite omitir o cambiar las asignaciones antes de aplicar. Los WAV se convierten al formato que realmente tenga cada archivo del robot, y las huellas se calculan sobre el resultado convertido.

## Separación de backups

Un backup exportado usa `backup.json` y `kind: vozlab-backup`. Conserva destinos, permisos y hashes de los originales. No se importa como un pack de voces: evita confundir una copia de recuperación con una personalización. Los originales del programa se restauran con los botones de la sección Backups.
