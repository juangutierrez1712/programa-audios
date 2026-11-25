# Hoja de ruta (posibles mejoras)

Ordenadas por valor para el cliente. Todas encajan en la arquitectura actual (nuevo `Backend` +
entrada en `models/manifest.json`), pero **cada modelo nuevo exige revisar la licencia de sus pesos**.

1. **Mejor calidad general**: modelos BS-RoFormer / Mel-RoFormer (comunidad UVR / MVSEP) superan a
   Demucs en voces. Pesos casi siempre con licencia ambigua.
2. **Voz principal vs. coros**: modelos «karaoke» (UVR). Mejoraría mucho «Melodía/Armonía» en música cantada.
3. **Batería detallada** (bombo, caja, toms, platos): modelos «DrumSep». Licencias a revisar.
4. **Piano más limpio**: Demucs 6s es flojo en piano; buscar un modelo específico.
5. **Melodía/armonía para instrumentos**: transcripción con Basic Pitch (Spotify, Apache-2.0) para
   separar por notas y exportar MIDI más preciso.
6. Medidores de nivel por pista, forma de onda por pista, zoom.
7. Tempo y tonalidad: cambio de velocidad y transposición sin cambiar el tono (para estudiar).
8. Firma de código + actualización automática.
