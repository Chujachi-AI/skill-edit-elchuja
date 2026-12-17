# El config JSON

Las rutas son relativas a la carpeta del config. Las claves que empiezan con `_` son notas y se ignoran. Ejemplo completo: `assets/config_ejemplo.json`.

| Clave | Default | Qué es |
|---|---|---|
| `output` | (obligatoria) | MP4 final. Las muestras salen al lado (`_hoja.jpg`, `_muestra_0s.mp4`, `_preview.mp4`) |
| `work_dir` | `<carpeta de output>/_trabajo` | Caché de planos, máscaras y audio. Bórrala para empezar de cero |
| `size` | (obligatoria) | `[3840, 2160]`, `[1920, 1080]` o `[1080, 1920]` |
| `fps` | 30 | Los clips se conforman a este fps |
| `title.left` / `title.right` | (obligatorias) | Palabras display a los lados, p. ej. `WINTER.` / `EDITION.` |
| `title.center` | (obligatoria) | El lugar, en itálica |
| `title.handle` | (obligatoria) | Firma, p. ej. `by @tuusuario` |
| `title.ghost` | — | Palabra que parpadea al 30 % al inicio donde va la izquierda (la edición anterior). Opcional |
| `title.accent_color` | `[225, 30, 40]` | Color del punto final de la palabra derecha |
| `fonts.display` | (obligatoria) | `.ttf`/`.otf` ancha y ultra-bold (tipo Extended / Black) |
| `fonts.italic` | (obligatoria) | Serif bold itálica (tipo Playfair Display Bold Italic) |
| `fonts.italic_shear` | 0.0 | Inclinación falsa (0.2) si la fuente del lugar no es itálica |
| `layout` | según formato | Opcional: `x` (3 centros), `y`, `handle_y`, `size` (alto de letra / ancho), `word_width`. El script achica si las palabras se enciman |
| `song.path` | (obligatoria) | Archivo de la canción |
| `song.start` | 0 | Segundo de la canción en el cuadro 0. Debe ser ≥ `loop_crossfade` |
| `song.intro_until` | 0 | Segundo del drop: antes suena baja y filtrada |
| `song.intro_db` | −10 | Nivel de la intro |
| `song.intro_lowpass_hz` | — | Filtro de la intro (900 suena «del otro cuarto») |
| `song.loop_crossfade` | 0.3 | Fundido del final con lo que suena antes de `start` |
| `song.bpm`, `song.beat_offset` | — | Solo para avisos de cortes fuera de rejilla |
| `sfx.whoosh/impact/click/pop` | `"synth"` | Archivo de cada SFX o `"synth"` (de prueba) |
| `sfx_db` | −15/−12/−18/−16 | dB del SFX bajo la canción, por tipo |
| `color` | ver `color.md` | `target_mid`, `saturation`, `warmth`, `skin_fix`, `lips_fix` |
| `silhouettes` | `"auto"` | `auto` (Vision en Mac → rembg → destello), `vision`, `rembg` u `off` |
| `loop.frames` | 21 | Cuadros del plano final del loop (0.7 s) |
| `reference_frame` | — | JPG/PNG de la referencia: sale primero en la hoja para comparar color |
| `clips` | (obligatoria) | Lista de planos en orden (ver abajo) |

## Cada plano (`clips[]`)
| Clave | Default | Qué es |
|---|---|---|
| `path` | (obligatoria) | Archivo del clip |
| `in` | (obligatoria) | Segundo del clip donde empieza el plano. El 1.º necesita `in ≥ loop.frames / fps` |
| `frames` | (obligatoria) | Duración en cuadros (2–4 en la ráfaga) |
| `out` | `blocks` (o `cut` si ≤ 4 cuadros) | Transición de salida: `blocks`, `window`, `whip`, `light`, `flash`, `cut`. El último plano siempre sale en `flash`, `cut` o `whip` |
| `silhouette` | `out` | En `blocks`: la silueta sale del plano que sale (`out`) o del que entra (`in`) |
| `color` | `auto` | `auto`, `sdr`, `hlg` o `applelog` |
| `rotate` | 0 | 90, 180 o 270 si el clip viene girado |
| `id` | P01… | Nombre para la tabla de `--check` |

## Comandos
```bash
python3 scripts/build_titulo_loop.py cfg.json --check [--no-files]   # valida; --no-files no exige archivos
python3 scripts/build_titulo_loop.py cfg.json --still [7,60,140]      # hoja de cuadros (auto = cuadros clave)
python3 scripts/build_titulo_loop.py cfg.json --sample 5 [--from 4]   # 5 s a media resolución
python3 scripts/build_titulo_loop.py cfg.json --preview               # todo a media resolución
python3 scripts/build_titulo_loop.py cfg.json [--scale 1]             # final
```
