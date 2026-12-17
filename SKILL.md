---
name: skill-edit-elchuja
description: 'Arma por código (Python + ffmpeg) un edit corto de título o anuncio estilo «WINTER. Los Cabos EDITION.» con los clips, la canción y las tipografías del usuario; texto fijo palabra / lugar en itálica / palabra con firma «by @usuario», transiciones de bloques con silueta blanca, barridos, ráfaga de planos de 2–4 cuadros, SFX en cada transición y loop perfecto de ~10 s. Úsala cuando digan «edit de título», «edit tipo Winter Edition», «video anuncio de viaje que haga loop», «edición tipo WINTER. EDITION.», «haz un edit con mis clips del viaje que termine en loop», «title edit», «travel edition loop edit», «make a looping title reel». No sirve para vlogs largos ni para videos con voz o subtítulos.'
---

# Edit de título con loop («WINTER. Lugar EDITION.»)

**Lo esencial**
- ~10 s, 16:9 o 9:16 **sin barras**, 30 fps, −14 LUFS.
- Texto fijo todo el video: `PALABRA.` · *Lugar* · `PALABRA.` y abajo «by @usuario». Entra a parpadeo y **sale igual al final**.
- Primera mitad: planos de 0.4–0.9 s unidos por **bloques + silueta blanca**. Segunda mitad: barridos (whip, **nunca giros**), cortes y una **ráfaga de 2–4 cuadros**.
- **Loop perfecto**: el último plano es el mismo clip del inicio, con el mismo color, y la canción sigue sin corte.
- **SFX en cada transición** (whoosh, impact, click, pop) de −12 a −18 dB bajo la canción.
- Color simple: sin LUTs, sin levantar negros, nada quemado, piel solo con máscaras suaves.
- **Muestra antes del final**: hoja de cuadros o 5 s. Sin OK no hay render completo.

Todo el armado lo hace `scripts/build_titulo_loop.py` desde un config JSON. Tú eliges clips, escribes el config y revisas.

## 0 · Verifica el entorno
```bash
python3 -c "import numpy, PIL; print('ok')"   # si falla: pip install numpy pillow
ffmpeg -version | head -1                       # si falla: brew install ffmpeg / apt install ffmpeg
swiftc --version 2>/dev/null || python3 -c "import rembg" 2>/dev/null || echo "sin siluetas"
```
- Siluetas: en Mac usa Apple Vision (`swiftc`, viene con las Command Line Tools). En otros sistemas: `pip install rembg onnxruntime`. Sin ninguno, la silueta se vuelve destello blanco: avísale al usuario.
- En claude.ai (code execution) no hay Vision ni GPU: corre a 1080p, con `"silhouettes": "rembg"` si se puede instalar, o `"off"`.

## 1 · Pide solo lo que cambia el video
1. Carpeta de clips (idealmente 20–40 tomas cortas del viaje).
2. Canción (archivo de audio suyo) y el segundo donde quiere el «drop».
3. Textos: palabra izquierda («WINTER.»), lugar («Los Cabos»), palabra derecha («EDITION.»), firma («by @usuario») y, si quiere, una palabra fantasma que parpadea al inicio (la edición anterior).
4. Dos tipografías: una display ancha y muy gruesa, y una serif bold itálica. Rutas a `.ttf`/`.otf`.
5. Formato: 16:9 (3840×2160 o 1920×1080) o 9:16 (1080×1920).
6. SFX propios (opcional). Si no hay, el script sintetiza unos de prueba: dile que los cambie.

## 2 · Elige los clips
Lee `references/clips.md` (qué buscar para cada uno de los 28 lugares). Haz una hoja de contacto de los crudos para decidir sin abrir uno por uno:
```bash
for f in clips/*; do ffmpeg -v error -y -ss 1 -i "$f" -frames:v 1 -vf scale=320:-2 "hojas/$(basename "$f").jpg"; done
ffmpeg -v error -y -pattern_type glob -i 'hojas/*.jpg' -vf tile=6x6 hoja_crudos.jpg
```

## 3 · Escribe el config
Copia `assets/config_ejemplo.json` junto a los clips y edítalo. Cada clave está explicada en `references/config.md`. Rutas relativas al config.
```bash
python3 scripts/build_titulo_loop.py mi_config.json --check     # valida y muestra la línea de tiempo
```
Corrige todo `ERROR:` y lee los `aviso:` (repetidos, sin ráfaga, duración fuera de ~10 s).

## 4 · Muestra → final
```bash
python3 scripts/build_titulo_loop.py mi_config.json --still      # hoja de cuadros clave (JPG) a media resolución
python3 scripts/build_titulo_loop.py mi_config.json --sample 5   # primeros 5 s con audio
python3 scripts/build_titulo_loop.py mi_config.json              # final a la resolución del config
```
- Enséñale la hoja o la muestra al usuario y espera su OK. Si dio `reference_frame`, la hoja lo pone primero para comparar el color lado a lado.
- Ajustes de color: `references/color.md`. De sonido: `references/sonido.md`. La anatomía cuadro por cuadro: `references/anatomia.md`.
- Los planos ya renderizados quedan en caché (`work_dir`): cambiar texto o transiciones no vuelve a decodificar.

## 5 · Verifica antes de entregar
```bash
ffmpeg -v error -stream_loop 2 -i salida/mi_edit.mp4 -c copy loop_x3.mp4         # míralo 3 veces seguidas: el corte no debe notarse
ffmpeg -i salida/mi_edit.mp4 -af ebur128 -f null - 2>&1 | grep -A1 "Integrated"    # ≈ −14 LUFS
```
Checklist: no hay barras negras · ningún giro · cada transición suena · el texto sale como entró · la piel no se ve gris, naranja ni rosa · nada quemado.

## Si algo falla
- `in debe ser ≥ …`: el primer clip necesita ~0.7 s ANTES de su entrada (de ahí sale el plano final del loop). Mueve su `in`.
- Un plano repite su último cuadro: el clip es más corto que `in + frames`. Baja `in`.
- Clip HDR que se ve lavado o neón: fuerza `"color": "hlg"` o `"applelog"` en ese clip (ver `references/color.md`).
- Dos intentos fallidos con lo mismo: para y pregunta al usuario con la hoja de cuadros enfrente.
