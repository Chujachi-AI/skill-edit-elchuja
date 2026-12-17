# Sonido

**Lo esencial**
- La canción manda: elige el tramo **antes** de cortar. Entra baja o filtrada y **explota en el drop** (~2.4 s).
- Cortes en el beat o en el medio beat. Con `bpm`, `--check` marca los cortes que caen a más de 1 cuadro del medio beat.
- **SFX en cada transición**, de −12 a −18 dB bajo la canción.
- La canción **sigue a través del loop**: el final se funde con lo que suena justo antes del inicio.
- Master a **−14 LUFS** integrados, pico real −1 dBTP (dos pasadas de `loudnorm`, medido después).

## La canción (`song`)
- `path`: archivo del usuario (mp3, wav, m4a). Usa solo música con derechos para publicar, o agrégala después en la app de la red social.
- `start`: segundo de la canción que suena en el cuadro 0. Elige el punto para que el drop caiga en `intro_until` (p. ej. drop de la canción en 52.4 s y `intro_until` 2.4 → `start` 50.0).
- `intro_until` (s): hasta aquí suena baja (`intro_db`, −10) y filtrada (`intro_lowpass_hz`, 900). En ese instante explota. Pon `0` si quieres la canción completa desde el inicio.
- `loop_crossfade` (0.3 s): fundido de potencia constante entre el final del video y lo que suena justo antes de `start`. Por eso `start` debe ser ≥ ese valor.
- `bpm` y `beat_offset` (segundo del primer beat dentro del video): solo para el aviso de cortes fuera de rejilla. Mide el tempo con un detector (`aubio tempo cancion.mp3`, tu DAW o un sitio de BPM).

## SFX (`sfx`, `sfx_db`)
| Transición | SFX | Dónde |
|---|---|---|
| blocks | whoosh + impact | whoosh 6 cuadros antes del corte, impact en el corte |
| window | whoosh + pop | whoosh 8 cuadros antes, pop en el corte |
| whip | whoosh | 4 cuadros antes del corte |
| light | whoosh | 5 cuadros antes |
| flash | impact | 1 cuadro antes |
| cut (ráfaga incluida) | click | en el corte |
| entrada del texto | pop | cuadro 3 |
- El nivel se mide contra la canción: el RMS del SFX (su ventana más fuerte de 100 ms) queda `sfx_db` dB debajo del RMS de la canción. Default: whoosh −15, impact −12, click −18, pop −16.
- `"synth"` genera SFX de prueba. Para publicar usa SFX reales (bancos libres de regalías). Un archivo por tipo; el script corta el silencio del final.

## Revisión
- Escucha la muestra de 5 s: el drop debe caer en el cuadro donde entra el plano fuerte.
- Escucha el loop 3 veces (`ffmpeg -stream_loop 2 -i final.mp4 -c copy loop_x3.mp4`): no debe haber clic, hueco ni salto de tempo en el corte.
- Nada de huecos de silencio: si la canción tiene una pausa en ese tramo, mueve `start`.
- Si el usuario graba voz o el clip trae audio que quiere conservar, este formato no es el adecuado: es música + SFX.
