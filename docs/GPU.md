# Aceleración con GPU NVIDIA

La app funciona siempre con CPU. En Windows, `torch` de PyPI es solo CPU. Para usar una NVIDIA:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1 -Gpu
```

(instala la variante CUDA de PyTorch desde download.pytorch.org; ajusta `cu128` en el script a la que
indique https://pytorch.org para tu driver).

- En «Procesador», «Automático» usa la GPU si existe y tiene ≥ 2,5 GB libres; si no, CPU con aviso.
- «GPU NVIDIA» aparece desactivado si no hay GPU compatible (nunca falla en silencio).
- Ante «out of memory» el motor responde con el código `MEMORY` y sugiere usar CPU.
- La variante CUDA añade ~2,5 GB al instalador. Se recomienda distribuir la edición CPU y ofrecer la
  GPU como instalación aparte.
- Gráficas AMD/Intel: no soportadas en esta versión (DirectML no está verificado con Demucs).
