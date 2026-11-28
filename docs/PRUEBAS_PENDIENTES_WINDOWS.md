# Estado de verificación

Este proyecto se construyó y probó en **Linux** (no había Windows ni acceso a los pesos del modelo
en ese entorno). Abajo, qué está comprobado y qué hay que comprobar en un PC con Windows.

## Verificado automáticamente (40 pruebas, `pytest`)

- Canal completo con un separador «oráculo» (devuelve las pistas reales): se guardan las seis pistas,
  suman la mezcla (error < 1e-5) y las vacías o débiles quedan marcadas, no ocultas.
- «Exportar pistas…»: elegidas + «Otros» con el resto reconstruyen la mezcla; melodía y sus orígenes
  no se pueden exportar juntas (el diálogo las desmarca).
- **Arquitectura real de Demucs HTDemucs 6 fuentes** (pesos aleatorios): formas, segmentación de
  canciones largas, progreso y complemento «Otros» exacto.
- Misma duración, frecuencia y canales que la entrada (mono, 48 kHz, MP3).
- Rutas con espacios, tildes, ñ y Unicode. Sin temporales residuales. Cancelación.
- Melodía/armonía (paso aparte, comando `melody`): melodía + armonía = pistas de origen; las notas MIDI
  coinciden con la melodía real (> 85 %); se silencian los orígenes al cargarlas.
- Mezclador: reproducción idéntica a la exportación muestra a muestra; mute/volumen sin detener ni
  rebobinar; seek con crossfade sin discontinuidad; pausa/continuar; solo + mute; recorte (preguntar,
  bajar ganancia, float).
- Proyecto `.separa` con rutas relativas (la carpeta se puede mover).
- Motor por subproceso: `status`, error `MODEL_MISSING` sin generar pistas, `FORMAT`, hash de modelo
  corrupto, clasificación de errores.
- Interfaz (Qt offscreen): arranca, consulta el motor, carga proyecto, seek, cierre sin procesos vivos.
- Empaquetado PyInstaller compilado en Linux: SeparaStudio + SeparaEngine arrancan, el motor congelado responde, incluye los datos de Demucs y ningún peso de modelo. (En Windows hay que repetirlo: punto 11.)

## Pendiente en Windows (hazlo en este orden)

| # | Prueba | Cómo |
|---|---|---|
| 1 | Entorno y pruebas | `scripts\setup_dev.ps1` → deben pasar las 40 pruebas |
| 2 | Descarga y verificación del modelo | botón «Descargar modelo» o `--engine install-model` |
| 3 | **Calidad real** | `scripts\evaluate.py` con la canción sintética y con 2–3 multipistas reales |
| 4 | Reproducción | play/pausa/stop, espacio, mute/solo/volumen durante la reproducción, seek arrastrando |
| 5 | Cambio de dispositivo | desconectar auriculares USB/Bluetooth durante la reproducción |
| 6 | Suspensión | suspender Windows reproduciendo y volver |
| 7 | Canción larga (8–10 min) | memoria y tiempo en CPU |
| 8 | GPU (si hay NVIDIA) | `setup_dev.ps1 -Gpu`; comparar tiempos y que las pistas sean equivalentes |
| 9 | Rutas | carpeta en OneDrive, en un USB, en otra unidad (D:), nombre muy largo |
| 10 | Archivo bloqueado | exportar mezcla sobre un WAV abierto en otro programa → mensaje claro |
| 11 | Compilación | `scripts\build_windows.ps1` (o GitHub Actions) |
| 12 | Instalación limpia | en una máquina/VM sin Python: instalar, separar, desinstalar |
| 13 | Doble clic en `.separa` | abre la app con el proyecto |
| 14 | Escalado | 100 %, 150 %, 200 % y monitor 4K; tema claro/oscuro; contraste alto |
| 15 | Lector de pantalla | Narrador: nombres de botones y deslizadores |
| 16 | Defender / SmartScreen | sin firma aparecerá el aviso de SmartScreen (esperado) |

## Limitaciones conocidas

- Los pesos `htdemucs_6s` tienen licencia probablemente **no comercial** (ver LICENCIAS_Y_MODELOS.md).
- Piano: calidad limitada (lo dicen los autores del modelo).
- Melodía/armonía: experimental (análisis de señal, no un modelo entrenado).
- Pistas cargadas en memoria: ~85 MB por pista para 4 min estéreo (8 pistas ≈ 700 MB de RAM).
- Sin firma Authenticode: no apto para distribución pública todavía.
