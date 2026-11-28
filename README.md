# Separa Studio

Aplicación de escritorio para **Windows 10/11** que separa una canción (MP3, WAV, FLAC, OGG, AIFF)
en pistas independientes **en el propio equipo, sin internet ni suscripciones**:

| Pista | Cómo se obtiene |
|---|---|
| Voces | Demucs v4 (`htdemucs_6s`) |
| Batería / percusión | Demucs v4 |
| Bajo | Demucs v4 |
| Guitarra | Demucs v4 (calidad aceptable) |
| Piano y teclados | Demucs v4 (**calidad limitada**: los autores avisan de sangrado y artefactos) |
| Otros | Todo lo que el modelo no reconoce como lo anterior (vientos, cuerdas, sintetizadores…) |
| Melodía / Armonía *(experimental, paso aparte)* | Análisis de altura + máscara armónica sobre las pistas que elijas. Exporta también `Melodia.mid` |

**Flujo: separar todo primero, elegir después.** Se separan siempre las seis pistas en una pasada (elegir
antes no ahorraría tiempo). Cada pista muestra su nivel y, si el modelo encontró muy poco, la etiqueta
«POSIBLEMENTE VACÍA» o «VACÍA» (nada se oculta: decide el oído). Luego puedes **escuchar todas las
pistas sincronizadas** con mute, solo y volumen, mover el cabezal, **Exportar pistas…** (eliges cuáles;
lo no elegido puede ir a «Otros» y la suma sigue reconstruyendo la canción), calcular **Melodía y
armonía…** sobre las pistas que elijas, **exportar la mezcla** tal como suena y **guardar el proyecto**.

![Captura](docs/captura.png)

## Puesta en marcha (desarrollo, Windows)

```powershell
# 1. Python 3.12 x64 desde python.org (marca «Add python.exe to PATH» o usa el lanzador py)
powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1      # crea .venv, instala y pasa las pruebas
.\.venv\Scripts\python.exe -m separa --engine install-model          # descarga el modelo (~55 MB, una vez)
.\.venv\Scripts\python.exe -m separa                                  # abre la aplicación
```

(El modelo también se puede descargar desde el botón de la propia app.)

## Compilar el instalador

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

Genera `dist\SeparaStudio\` (portable), `dist\release\SeparaStudio-Setup-0.1.0-x64.exe` (si tienes
Inno Setup 6) y `SHA256SUMS.txt`. El mismo proceso corre en GitHub Actions
(`.github/workflows/windows.yml`) en cada push a `main`.

## Probar la separación

```powershell
.\.venv\Scripts\python.exe scripts\make_test_audio.py --seconds 60        # canción sintética con pistas de referencia
.\.venv\Scripts\python.exe scripts\evaluate.py "test_audio\Cancion de prueba (sintetica)"
```

`evaluate.py` separa con el modelo real y mide la calidad (SDR) contra las pistas originales.
Para audio real, ver [docs/AUDIO_DE_PRUEBA.md](docs/AUDIO_DE_PRUEBA.md).

## Documentación

- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): cómo está construido y por qué.
- [docs/LICENCIAS_Y_MODELOS.md](docs/LICENCIAS_Y_MODELOS.md): **léelo antes de vender o distribuir**.
- [docs/PRUEBAS_PENDIENTES_WINDOWS.md](docs/PRUEBAS_PENDIENTES_WINDOWS.md): qué está verificado y qué falta.
- [docs/GPU.md](docs/GPU.md): aceleración con NVIDIA.
- [docs/HOJA_DE_RUTA.md](docs/HOJA_DE_RUTA.md): mejoras posibles (batería detallada, coros, mejores modelos…).

## Estructura

```
separa/              código de la aplicación
  engine/            motor de separación (proceso aparte, JSON Lines)
  ui/                interfaz PySide6 (Qt)
  mixer.py           mezclador sample-accurate y exportación offline
  stem_export.py     «Exportar pistas…» (elegir pistas + resto en «Otros»)
models/manifest.json modelos permitidos, hashes y licencias
scripts/             entorno, compilación, audio de prueba, evaluación, licencias
packaging/           PyInstaller + Inno Setup
tests/               40 pruebas automáticas (pytest)
```
