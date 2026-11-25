# Licencias y modelos (leer antes de vender o distribuir)

> No soy abogado; esto es un resumen técnico de lo que dicen las fuentes oficiales para que tomes
> una decisión informada con tu cliente.

## El punto crítico: los pesos de `htdemucs_6s`

- **Código de Demucs: MIT** (libre, incluso comercial).
- **Pesos del modelo de 6 fuentes:** el README oficial de Demucs dice que la licencia de los pesos
  **no está clara**, que MUSDB contiene material solo para investigación y que la variante de 6
  fuentes, entrenada con datos internos de Meta, **probablemente es CC BY-NC** (no comercial).
  Fuente: https://github.com/adefossez/demucs (sección *License*).

### Qué significa en la práctica

| Uso | Situación |
|---|---|
| Herramienta privada para un músico (uso personal, no se vende) | Riesgo bajo; es el uso que la licencia NC permite. |
| Vender la app, o usarla para dar un servicio de pago de separación | **No está cubierto** con estos pesos. |
| Incluir los pesos dentro del instalador | No recomendado: por eso la app los descarga aparte. |

`models/manifest.json` lo registra así (`commercial_use_allowed: false`,
`redistribution_allowed: false`) y la compilación comprueba que no haya pesos dentro de `dist`.

### Si el cliente necesita uso comercial

La arquitectura ya admite cambiar de modelo (manifiesto + `Backend`). Opciones a evaluar con
el cliente, verificando la licencia **de los pesos** de cada una:

1. Licenciar un modelo comercialmente (p. ej. acuerdos con proveedores de separación).
2. Entrenar un modelo propio con Demucs (código MIT) sobre datos con licencia comercial.
3. Otros modelos públicos (familia BS-RoFormer / MDX de la comunidad UVR): la mayoría tienen
   pesos con licencia ambigua o no comercial; revisar uno a uno.

## Componentes LGPL

- **Qt (PySide6)** y **libsndfile** son LGPL y se distribuyen como DLL separadas y sustituibles.
  `THIRD_PARTY_NOTICES.md` y `LICENSES/` se generan desde los paquetes instalados
  (`scripts/collect_licenses.py`); el script de compilación descarga además los textos LGPL/GPL de Qt.
- Antes de vender: incluir oferta de código fuente de las bibliotecas LGPL (o el código mismo) y
  revisar el aviso con el cliente.

## Firma de código

Un instalador sin firmar Authenticode mostrará el aviso de **SmartScreen** («Windows protegió su PC»).
Para distribuirlo a terceros hace falta un certificado de firma de código (OV/EV) y firmar
`SeparaStudio.exe`, `SeparaEngine.exe` y el instalador con sello de tiempo RFC 3161. El `.iss` tiene
la línea `SignTool` preparada. Nunca guardes certificados ni contraseñas en el repositorio.

## Nombre del producto

Se usa «Separa Studio» como nombre provisional. «Limbus Split Pro» es el nombre del producto del
video; no lo uses. Para renombrar: `separa/__init__.py` (APP_NAME), `packaging/installer.iss`,
`packaging/version_info.txt`.
