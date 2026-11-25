# Avisos de terceros — Separa Studio

Generado automáticamente por `scripts/collect_licenses.py` desde los paquetes instalados.
Los textos completos están en la carpeta `LICENSES/`.

## Modelo de separación (NO incluido en el instalador)

- **Demucs v4 `htdemucs_6s`** — código MIT (Meta Platforms, Inc.). Los **pesos** se descargan
  aparte por el usuario. Según el README oficial, su licencia *no es clara* y «probablemente
  CC BY-NC» (solo uso no comercial). Ver `docs/LICENCIAS_Y_MODELOS.md`.

## Paquetes

| Paquete | Versión | Licencia | Archivos | Nota |
|---|---|---|---|---|
| anyio | 4.15.1 | MIT | 1 |  |
| cffi | 2.1.1 | MIT-0 | 1 |  |
| click | 8.5.0 | BSD-3-Clause | 1 |  |
| colorama | 0.4.6 | BSD License | 1 |  |
| cuda-bindings | 13.5.0 | Apache-2.0 | 1 |  |
| cuda-pathfinder | 1.9.1 | Apache-2.0 | 1 |  |
| cuda-toolkit | 13.2.2 | Ver archivo de licencia | 0 |  |
| demucs | 4.1.0 | MIT License | 1 |  |
| einops | 0.8.2 | MIT | 1 |  |
| filelock | 4.3.1 | MIT | 1 |  |
| fsspec | 2026.9.0 | BSD-3-Clause | 1 |  |
| h11 | 0.16.0 | MIT | 1 |  |
| hf-xet | 1.8.0 | Apache-2.0 | 1 |  |
| httpcore2 | 2.13.1 | BSD-3-Clause | 1 |  |
| httpx2 | 2.13.1 | BSD-3-Clause | 1 |  |
| huggingface_hub | 2.4.0 | Apache-2.0 | 1 |  |
| idna | 3.20 | BSD-3-Clause | 1 |  |
| Jinja2 | 3.1.6 | BSD License | 1 |  |
| julius | 0.2.8 | MIT License | 1 |  |
| lameenc | 1.9.0 | LGPL-3.0-or-later | 1 | Envuelve LAME (LGPL-2.0). No se usa para leer audio en esta app; lo arrastra demucs. |
| MarkupSafe | 3.0.3 | BSD-3-Clause | 1 |  |
| mpmath | 1.3.0 | BSD | 1 |  |
| networkx | 3.7 | BSD-3-Clause | 1 |  |
| numpy | 2.5.3 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 20 |  |
| nvidia-cublas | 13.4.1.3 | LicenseRef-NVIDIA-Proprietary | 1 |  |
| nvidia-cuda-cccl | 13.3.5.0.6 | LicenseRef-NVIDIA-Proprietary | 2 |  |
| nvidia-cuda-nvrtc | 13.2.86 | LicenseRef-NVIDIA-Proprietary | 1 |  |
| nvidia-cudnn-cu13 | 9.26.0.51 | LicenseRef-NVIDIA-Proprietary | 1 |  |
| nvidia-cusparselt-cu13 | 0.8.1 | NVIDIA Proprietary Software | 1 |  |
| nvidia-nccl-cu13 | 2.30.7 | LicenseRef-NVIDIA-Proprietary | 1 |  |
| nvidia-nvshmem-cu13 | 3.7.2 | LicenseRef-NVIDIA-Proprietary | 1 |  |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | 5 |  |
| pycparser | 3.0 | BSD-3-Clause | 1 |  |
| PySide6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 | Qt 6 bajo LGPL-3.0, enlazado dinámicamente (DLL Qt6*.dll sustituibles). Código fuente de Qt: https://download.qt.io/official_releases/qt/ |
| PySide6_Addons | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 |  |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 |  |
| PySide6_Pdf | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 |  |
| PySide6_WebEngine | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 |  |
| PyYAML | 6.0.3 | MIT | 1 |  |
| safetensors | 0.8.0 | Apache Software License | 1 |  |
| scipy | 1.18.1 | Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers. | 5 |  |
| setuptools | 84.2.1 | MIT | 19 |  |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | 0 |  |
| sounddevice | 0.5.6 | MIT | 1 | Incluye PortAudio (licencia MIT) como DLL. |
| soundfile | 0.14.0 | BSD 3-Clause License | 3 | Incluye libsndfile (LGPL-2.1) como DLL enlazada dinámicamente; se puede sustituir reemplazando el archivo libsndfile*.dll de la instalación. |
| sphn | 0.2.1 | Ver archivo de licencia | 1 |  |
| sympy | 1.14.0 | BSD | 3 |  |
| torch | 2.15.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | 65 | Incluye bibliotecas de terceros (oneDNN, etc.); ver su licencia completa en LICENSES/torch. |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | 1 |  |
| triton | 3.9.0 | MIT | 1 |  |
| truststore | 0.10.4 | MIT | 1 |  |
| typing_extensions | 4.16.0 | PSF-2.0 | 1 |  |

## Aviso LGPL

Qt (PySide6) y libsndfile se distribuyen bajo LGPL y se cargan como bibliotecas dinámicas
independientes. Puedes sustituirlas por versiones modificadas reemplazando las DLL
correspondientes en la carpeta de instalación. Si necesitas el código fuente exacto de
estas bibliotecas, solicítalo al editor de la aplicación (oferta válida 3 años).
