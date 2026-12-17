# Anatomía del edit (cuadro por cuadro, 30 fps)

**Lo esencial**
- 298 cuadros = 9.93 s: 28 planos + el plano del loop. `assets/config_ejemplo.json` trae esta estructura exacta.
- 0–4.3 s: 7 planos de 0.4–0.9 s con la transición firma (bloques + silueta blanca).
- 4.3–9.2 s: barrido, jump cut, barrido de luz, barrido, cortes en el beat y una ráfaga de 11 planos de 2–4 cuadros.
- 9.2–9.9 s: destello a blanco y vuelta al primer clip (loop).

## Línea de tiempo
| # | Cuadros | Dura | Qué va | Salida (`out`) |
|---|---|---|---|---|
| A | 0–12 | 0.43 s | Llegada: dos personas se saludan, cuerpo entero. **Es el clip del loop** | blocks |
| B | 13–26 | 0.47 | De espaldas caminando | blocks (silueta del que entra) |
| C | 27–41 | 0.50 | Caminando hacia cámara | blocks |
| D | 42–54 | 0.43 | Siguiendo de espaldas | blocks (silueta del que entra) |
| E | 55–80 | 0.87 | De frente, brazos abiertos | blocks |
| F | 81–103 | 0.77 | Bajando una escalera de frente | window |
| G | 104–128 | 0.83 | Plano sin persona que pasa (barco, coche) | blocks (silueta del que entra) |
| H | 129–142 | 0.47 | POV o persona girando | whip |
| I1, I2 | 143–179 | 0.73 + 0.50 | Lugar icónico con amigo; jump cut en el mismo lugar | cut, cut |
| J | 180–194 | 0.50 | Alguien señala el paisaje | light |
| K | 195–200 | 0.20 | Contrapicado (palmeras, árboles) | whip (en la ref era un giro: aquí **nunca giros**) |
| L–P | 201–242 | 0.17–0.43 | Contrapicados, monumento, contraluz, dos de espaldas, letrero | cut |
| Q–Z | 243–270 | 2–4 cuadros c/u | **Ráfaga**: pies, escalones, detalle, techo, calle, neón, amigos, comida | cut |
| AA | 271–276 | 0.20 | Letrero o sol | flash |
| LOOP | 277–297 | 0.70 | El clip de A desde 0.7 s antes de su entrada | (empalma con el cuadro 0) |

## Transiciones (lo que hace el script)
- **blocks** (la firma):
  1. Hasta 10 cuadros antes del corte aparecen rectángulos del plano que entra, en sus mismas coordenadas (es una máscara, no una ventanita). Son 1–2 a la vez, pegados a bordes o esquinas, y cambian de lugar cada 2 cuadros.
  2. En los últimos 2–4 cuadros la persona se vuelve **silueta blanca sólida con resplandor** (máscara de persona por cuadro). Va encima del texto. `silhouette: "in"` la toma del plano que entra (úsalo cuando el que sale no tiene persona).
  3. Corte seco; 2 cuadros con restos en bloque del plano anterior.
- **window**: el plano que entra aparece como rectángulo arriba a la izquierda los últimos 8 cuadros.
- **whip**: desenfoque horizontal en rampa los últimos 7 cuadros del que sale y los primeros 3 del que entra. Sustituye cualquier giro (spin).
- **light**: silueta del brazo 3 cuadros y una banda de luz blanca que barre de izquierda a derecha.
- **flash**: el plano se quema a blanco en 3 cuadros (55 %, 75 %, 60 %) y corta.
- **cut**: corte seco en el beat o medio beat. En la ráfaga, todos los cortes son `cut`.

## Texto
- Una fila a media altura: izquierda en x 0.19, lugar al centro, derecha en x 0.82 (en 9:16: 0.20 / 0.50 / 0.80). Firma centrada en y 0.95 (0.90 en 9:16, para librar la interfaz de Instagram y TikTok).
- Izquierda y derecha: display ancha ultra-bold en mayúsculas, blanca, con tracking para que las dos palabras midan lo mismo. **El punto final de la derecha va en rojo** (`accent_color`).
- Lugar y firma: serif bold itálica, blanca. Si la fuente no es itálica, `italic_shear: 0.2` la inclina.
- Entrada escalonada en los cuadros 1–8:
  - la firma pasa de desenfocada a nítida (1–5);
  - el lugar aparece con fundido y desenfoque (3–5);
  - la palabra derecha parpadea: 30 %, 0, 40 %, 0 y queda fija en el 7;
  - la palabra fantasma parpadea al 30 % en los cuadros 5 y 7 donde irá la izquierda, que queda fija en el 8.
- **Salida**: los últimos 8 cuadros repiten la entrada al revés, así el último cuadro empata con el cuadro 0.
- El texto no se mueve ni escala; solo lo tapan las siluetas.

## Loop
- El plano LOOP es el clip de A desde `in − 0.7 s` hasta `in`. Como A arranca justo en `in`, el final pasa al inicio sin salto de imagen.
- LOOP usa **exactamente el grade de A** (se mide una vez y se reutiliza).
- Audio: el final se funde con lo que suena justo antes de `song.start`, así la canción sigue a través del corte (ver `sonido.md`).
- Comprobación: verlo 3 veces seguidas (`ffmpeg -stream_loop 2 …`). Si se nota el salto, revisa que A no tenga un movimiento brusco en `in` y que no haya `flash` en el plano LOOP.

## Entrega
- 16:9 a 3840×2160 o 1920×1080, o 9:16 a 1080×1920. Siempre a pantalla llena: el script recorta para cubrir (cover), sin barras.
- H.264 yuv420p, BT.709, AAC 320k, −14 LUFS, pico real −1 dBTP.
