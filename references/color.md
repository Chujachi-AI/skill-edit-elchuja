# Color simple y seguro

**Lo esencial**
- **Sin LUTs de look.** Solo conversión técnica (HDR/Log → Rec.709) y ajustes chicos con topes.
- **Nunca levantes el negro.** Todo ajuste de brillo multiplica el pixel: el negro se queda en 0. Negros lechosos = error.
- **Nada quemado**: una rodilla escala el pixel para que nada pase de 0.92, sin cambiar su color.
- **Piel** solo con máscara de persona suave (con pluma, siguiendo la silueta); **nunca una caja** ni una ventana con borde.
- **Labios** rojo natural: ni rosa ni naranja.
- Se juzga **junto a un cuadro de referencia** (`reference_frame`), no de memoria.
- Valores fijos por plano (se miden una vez en el cuadro medio): así las caras no parpadean.

## Qué hace el script con cada clip
1. **Detecta el tipo** (`"color": "auto"`): HLG (iPhone HDR, `color_transfer = arib-std-b67`) o SDR.
   - **Apple Log** no se detecta solo: se ve gris y plano. Pon `"color": "applelog"` en esos clips.
   - HDR PQ (Dolby Vision, HDR10): expórtalo antes a SDR o HLG; si no, sale con el contraste mal.
2. **Convierte natural**:
   - HLG: curva HLG inversa → matriz BT.2020→709 → rodilla suave en la luminancia → gamma 709.
   - Apple Log: fórmula oficial de Apple Log → matriz → hombro Reinhard → gamma 709.
   - SDR: tal cual.
3. **Grade del plano** (`color` en el config):
   - `target_mid` (0.40): exposición. La ganancia se limita a 0.8–1.25 y a que las altas no pasen de 0.92.
   - `saturation` (1.05): 0.9–1.15. Más que eso se ve «filtro».
   - `warmth` (0.0): −1 a 1, tinte cálido o frío muy leve con la luminancia intacta. Para hora dorada, 0.3–0.5.
   - `skin_fix` (true): si hay máscara de persona, lleva el matiz de la piel a 9–16° y le da saturación mínima. Solo dentro de la persona.
   - `lips_fix` (0.0): 0.3–0.8 si la muestra enseña boca rosa o magenta.
4. **Rodilla** a 0.92 y **grano fino** de luma (1.5 %): el grano evita bandas en cielos.

## Cómo revisar
- Hoja con `reference_frame`: cuadro de la referencia a la izquierda y los tuyos al lado. Compara piel, negros y cielo.
- Piel: ni gris, ni amarilla, ni naranja, ni rosa. Los brillos de la cara conservan color.
- Negros: con detalle pero profundos.
- Cielo: celeste o crema, no blanco plano. Si está quemado desde el crudo, no se recupera: cambia la toma.
- Mejillas al 200 %: no debe verse ningún borde de máscara.

## Si algo se ve mal
| Síntoma | Ajuste |
|---|---|
| Todo gris y plano | Ese clip es Log: `"color": "applelog"` |
| Colores neón o lavados en un clip de iPhone | Fuerza `"color": "hlg"` |
| Muy oscuro o muy claro | `target_mid` 0.35–0.45 |
| Piel naranja o amarilla | Que `skin_fix` sea true y haya máscaras (Vision/rembg); baja `warmth` |
| Boca rosa | `lips_fix` 0.5 |
| Clip azul de origen (sombra, noche) | Déjalo: solo grano. Forzarlo ensucia la piel |
