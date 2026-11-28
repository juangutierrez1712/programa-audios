# Arquitectura

## Decisión principal: Python + PySide6 en lugar de C#/WPF

El documento de referencia (prompt para Codex) recomienda C#/WPF para la interfaz más un motor
Python aparte. Aquí se usa **Python en las dos partes**, con la interfaz en **PySide6 (Qt 6)**:

- El motor de separación (Demucs/PyTorch) es Python sí o sí. Con C# habría que mantener dos lenguajes,
  dos toolchains y un protocolo entre ellos; con Python hay uno solo.
- Qt es nativo (no es web ni Electron), soporta escalado HiDPI, temas, accesibilidad y teclado.
- Se conserva lo importante de esa arquitectura: **el motor corre en un proceso aparte**,
  comunicado por **JSON Lines** por stdout, con cancelación controlada y sin bloquear la interfaz.

Si el cliente exige C#, la frontera ya está definida (ver «Protocolo del motor»): se puede escribir una
interfaz WPF que lance `SeparaEngine.exe` con los mismos argumentos.

## Procesos

```
SeparaStudio.exe (interfaz Qt)
   │  subprocess (lista de argumentos, CREATE_NO_WINDOW)
   ▼
SeparaEngine.exe --engine --cancel-file <tmp> --parent-pid <pid> separate --input … --out … --device auto
SeparaEngine.exe --engine --cancel-file <tmp> --parent-pid <pid> melody --folder … --sources piano,other
   stdout → eventos JSON (uno por línea)      stderr/log → %LOCALAPPDATA%\SeparaStudio\Logs
   stdin  = NUL (nunca una tubería)
```

Cancelar = la interfaz crea el archivo `--cancel-file`; el motor lo vigila cada 250 ms y también
se detiene si el proceso `--parent-pid` desaparece. Al cerrar la app se pide cancelar, se esperan 2 s
y se mata el proceso si sigue vivo.

**Por qué no se usa stdin:** en Windows, si un hilo está bloqueado leyendo una tubería, cualquier
`CreateProcess` posterior que herede handles se queda colgado. PyTorch lanza subprocesos al
importarse, así que el motor se congelaba al arrancar desde la interfaz (encontrado en las pruebas en
Windows; en Linux no ocurre). `tests/test_engine_cli_and_models.py` lo cubre.

### Protocolo del motor

| Evento | Campos |
|---|---|
| `stage` | `stage`, `message`, `progress` (0–1) |
| `progress` | `stage`, `progress` |
| `warning` | `message` (p. ej. GPU no disponible → CPU) |
| `track` | `id`, `name`, `path`, `color`, `rms_db`, `status` (`ok`/`weak`/`empty`), `experimental`, `sources` |
| `done` | `folder`, `samplerate`, `frames`, `device`, `seconds`, `notes`, `tracks` |
| `cancelled` | `message` |
| `error` | `code` (`MODEL_MISSING`, `MODEL_HASH`, `FORMAT`, `PERMISSION`, `NOT_FOUND`, `MEMORY`, `DISK_FULL`, `DOWNLOAD_FAILED`, `INTERNAL`), `message`, `hint` |
| `status` | `model` (instalado/faltan/corruptos), `cuda`, `gpu`, `torch` |

## Canal de separación (`separa/engine/separator.py`)

Flujo «separar todo primero, elegir después».

1. Lee el audio (soundfile/libsndfile: WAV, MP3, FLAC, OGG, AIFF; no hace falta FFmpeg).
2. Convierte a estéreo 44,1 kHz para el modelo; normaliza como Demucs.
3. Demucs `htdemucs_6s` en segmentos con solapamiento (canciones largas sin agotar memoria).
4. Vuelve exactamente al formato de entrada (frecuencia, canales, número de muestras).
5. El residuo de la red (mezcla − suma de fuentes) se suma a «Otros»: las seis pistas suman la mezcla.
6. Se guardan **las seis** (WAV 32 bits float, escritura atómica) en
   `<carpeta de trabajo>\<nombre canción>\`, con su nivel RMS y un estado:
   `ok`, `weak` (30 dB o más por debajo de la mezcla: posiblemente vacía o solo sangrado) o
   `empty` (< −60 dBFS). Nada se oculta: el usuario escucha y decide. Se escribe `informe_separacion.json`.

### Melodía / armonía (`run_melody`, comando `melody`)

Paso aparte sobre pistas ya separadas. Melodía + Armonía = suma exacta de las pistas de origen
(guardadas en `sources`). Si hay voz entre los orígenes, la altura se sigue sobre la voz; si no, sobre el
instrumento predominante (p. ej. la trompeta en «Otros»). Al cargarse, la interfaz silencia las pistas de
origen para no oír el material dos veces.

### Exportar pistas (`separa/stem_export.py`)

El usuario elige pistas; opcionalmente se escribe `Otros.wav` = suma de pistas base − suma de las elegidas,
de modo que lo exportado reconstruye la canción. Una derivada y sus orígenes no pueden ir juntas (el
diálogo desmarca automáticamente la que entra en conflicto y el módulo lo rechaza igualmente).
Destino por defecto: `<carpeta de la canción>\Exportadas\`.

## Mezclador (`separa/mixer.py`)

- Una sola salida de audio (PortAudio, WASAPI compartido en Windows con conversión de frecuencia),
  **un solo contador de muestras** para todas las pistas: no pueden desincronizarse.
- Mute/solo/volumen cambian una ganancia objetivo; la real la sigue con una rampa lineal por bloque
  (~23 ms): sin clics, sin parar la reproducción y sin mover el cabezal.
- Seek con crossfade de 512 muestras (~12 ms).
- La exportación usa **la misma fórmula** (`effective_gains` + `render_offline`) que la reproducción,
  offline y muestra a muestra. Si la mezcla supera 0 dBFS, se pregunta: bajar ganancia (se informa
  cuántos dB) o exportar en 32 bits float. Nunca se normaliza en silencio.
- Si el dispositivo desaparece (desconexión, suspensión) se intenta reabrir y se avisa.

## Rutas

| Qué | Dónde |
|---|---|
| Programa | `%LOCALAPPDATA%\Programs\Separa Studio` (por usuario) o `Program Files` (solo lectura) |
| Modelos | `%LOCALAPPDATA%\SeparaStudio\Models` |
| Cachés (torch, numba) | `%LOCALAPPDATA%\SeparaStudio\Cache` |
| Registros rotativos | `%LOCALAPPDATA%\SeparaStudio\Logs` |
| Resultados | la carpeta que elige el usuario (obligatorio antes de separar) |

## Modelos (`models/manifest.json`)

Cada modelo declara origen, licencia del código y de los pesos (por separado), permiso de
redistribución y uso comercial, capacidades y hash. La verificación es *fail-closed*: un archivo
ausente o con hash distinto impide separar (código `MODEL_MISSING`/`MODEL_HASH`). Los pesos **no se
incluyen en el instalador**; el usuario los descarga explícitamente (botón o
`--engine install-model`). Nunca se descargan en silencio durante una separación.
