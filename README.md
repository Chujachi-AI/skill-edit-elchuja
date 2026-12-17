# skill-edit-elchuja · skill para Claude

Haz con tus propios clips un edit corto de título tipo **«WINTER. Los Cabos EDITION.»**: texto fijo, transiciones de bloques con silueta blanca, barridos, ráfaga de planos, SFX en cada corte y un **loop perfecto** de ~10 s. Claude elige contigo los clips, escribe el config y arma el video por código (Python + ffmpeg).

Inspirado en el estilo de @elchuja.

## Qué necesitas
- Tus clips (20–40 tomas cortas: gente en movimiento, playa, hora dorada).
- Una canción (archivo de audio con derechos para publicar).
- Dos tipografías `.ttf`/`.otf`: una display ancha y muy gruesa, y una serif bold itálica (en Google Fonts hay opciones gratis).
- Python 3.9+ con `numpy` y `pillow`, y `ffmpeg`.
- Opcional, para las siluetas: Mac con Command Line Tools (`xcode-select --install`) o `pip install rembg onnxruntime`.

## Instalar en Claude Code
La forma fácil: abre Claude Code y pégale esto:

> Instálame la skill de https://github.com/Chujachi-AI/skill-edit-elchuja en ~/.claude/skills/skill-edit-elchuja y revisa que tenga numpy, pillow y ffmpeg.

A mano:
```bash
git clone https://github.com/Chujachi-AI/skill-edit-elchuja ~/.claude/skills/skill-edit-elchuja
pip install numpy pillow          # y ffmpeg: brew install ffmpeg (Mac) o apt install ffmpeg (Linux)
```
Reinicia Claude Code, ábrelo en la carpeta de tus clips y escribe: *«hazme un edit de título tipo Winter Edition con estos clips»*.

## Instalar en claude.ai
1. Activa la ejecución de código en Configuración → Capacidades.
2. En Configuración → Capacidades → Skills, sube el `.zip` (en GitHub: Code → Download ZIP).
3. En un chat nuevo, sube tus clips (cortos), la canción y las fuentes, y pide el edit. Ahí se renderiza mejor a 1080p y las siluetas pueden salir como destello blanco si no se puede instalar `rembg`.

## Cómo trabaja
1. Revisa que tengas todo instalado.
2. Te pregunta los textos, el formato (16:9 o 9:16) y el momento del drop.
3. Elige un clip para cada uno de los 28 lugares del formato.
4. Te enseña una **hoja de cuadros** o **5 s de muestra** antes de renderizar todo.
5. Con tu OK hace el final y revisa el loop y el volumen (−14 LUFS).

## Qué trae
- `SKILL.md`: las instrucciones para Claude.
- `references/`: anatomía cuadro por cuadro, elección de clips, color, sonido y el formato del config.
- `scripts/build_titulo_loop.py`: el motor (`--help` para ver opciones).
- `scripts/person_mask.swift`: máscara de persona con Apple Vision (se compila sola en Mac).
- `assets/config_ejemplo.json`: la estructura completa del formato para copiar y editar.

No incluye música, clips, fuentes ni SFX: usa los tuyos.

Licencia MIT.
