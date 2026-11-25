# Audio de prueba

## 1. Incluido: canción sintética con pistas de referencia

`test_audio/Cancion de prueba (sintetica)/` (30 s) contiene `mezcla.wav`, `mezcla.mp3` y
`referencia/` con Voz, Batería, Bajo, Guitarra y Piano por separado. Puedes generar otras:

```powershell
python scripts\make_test_audio.py --seconds 120 --name "Prueba larga"
```

Sirve para comprobar: duración y sincronía de todas las pistas, que «Otros» complementa bien,
que no hay archivos vacíos, exportación de mezcla, MP3, y como medida objetiva
(`scripts\evaluate.py`). **No** sirve para juzgar la calidad musical: los instrumentos son
sintéticos y el modelo está entrenado con grabaciones reales.

## 2. Grabaciones reales con pistas separadas (para medir calidad)

| Fuente | Qué ofrece | Licencia |
|---|---|---|
| **Cambridge-MT «Mixing Secrets» Free Multitrack Download Library** — https://cambridge-mt.com/ms/mtk/ | Cientos de multipistas reales (cada instrumento por separado, incluyendo guitarras y pianos). | Gratis para práctica y uso educativo. |
| **MUSDB18-HQ** — https://zenodo.org/records/3338373 | 150 canciones con voces, batería, bajo y «otros» separados (WAV). 22,7 GB; acceso por solicitud. | Solo uso académico. Usa el subconjunto *test* (Demucs se entrenó con *train*). |

Para usar un multipista con `evaluate.py`: suma en tu DAW las pistas de cada grupo y expórtalas como
`referencia\Voz.wav`, `Bateria.wav`, `Bajo.wav`, `Guitarra.wav`, `Piano.wav` (mismo inicio y duración),
y la suma de todas como `mezcla.wav`.

## 3. Prueba de oído con el cliente

Lo más útil al final: 3–5 canciones **del repertorio real del cliente** (estilos distintos, una con
piano protagonista, una con varias guitarras, una con coros). Anotar por pista: «sirve / sirve con
artefactos / no sirve».

## Qué esperar (orientativo)

Con música real, Demucs v4 suele dar voces, batería y bajo muy usables; guitarra aceptable; piano
con bastante sangrado. Melodía/armonía es experimental: funciona bien cuando hay una voz principal
clara y peor con varias voces o en música instrumental densa.
