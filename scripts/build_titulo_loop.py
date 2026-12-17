#!/usr/bin/env python3
"""Edit corto de título con loop perfecto (estilo «WINTER. <Lugar> EDITION.»).

Arma el video completo por código desde un config JSON: texto fijo con entrada a parpadeo, transición de bloques con
silueta blanca, barridos (whip), ventana, barrido de luz, ráfaga de planos de 2–4 cuadros, destello y loop perfecto
(mismo clip y mismo color al inicio y al final, el texto sale como entró, la canción sigue a través del corte).
Color simple y seguro (sin LUTs), SFX en cada transición y master a −14 LUFS.

Uso:
  python3 build_titulo_loop.py config.json --check            # valida y muestra la línea de tiempo (no renderiza)
  python3 build_titulo_loop.py config.json --still            # hoja de cuadros clave (JPG) para aprobar
  python3 build_titulo_loop.py config.json --sample 5         # primeros 5 s a media resolución, con audio
  python3 build_titulo_loop.py config.json --preview          # todo a media resolución
  python3 build_titulo_loop.py config.json                    # final a la resolución del config

Requiere: Python 3.9+, numpy, Pillow, ffmpeg/ffprobe en el PATH.
Siluetas (opcional): Apple Vision (macOS, compila scripts/person_mask.swift) o `pip install rembg`.
Sin ninguno de los dos, la silueta se reemplaza por un destello blanco.
"""
import argparse, json, os, shutil, subprocess, sys, random, wave, math
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

AQUI = os.path.dirname(os.path.abspath(__file__))
TRANS = ('blocks', 'window', 'whip', 'light', 'flash', 'cut')
PRE, POST = 24, 6                       # cuadros extra por plano (bloques del que entra / restos del que sale)
SR = 48000
RECTS = [(0, 0, 1, .45), (.55, 0, 1, .42), (0, .62, .36, 1), (.48, .5, .78, .78), (0, 0, .32, .36), (.6, .58, 1, 1),
         (.3, 0, .62, .18), (0, .7, .3, 1)]   # bloques pegados a bordes y esquinas (fracciones del cuadro)
WHIP_OUT = [10, 25, 45, 70, 100, 140, 180]  # radio del desenfoque horizontal (en 1/2160 del ancho)
WHIP_IN = [150, 70, 25]
SFX_POR_TRANS = {'blocks': [('whoosh', -6), ('impact', 0)], 'window': [('whoosh', -8), ('pop', 0)],
                 'whip': [('whoosh', -4)], 'light': [('whoosh', -5)], 'flash': [('impact', -1)], 'cut': [('click', 0)]}
SFX_DB = {'whoosh': -15, 'impact': -12, 'click': -18, 'pop': -16}


# ------------------------------------------------------------------ utilidades
def falla(msg):
    print('ERROR:', msg, file=sys.stderr); sys.exit(1)

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)

def rel(cfg_dir, p):
    if p is None: return None
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(cfg_dir, p))

def luma(a): return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]

def suave(x, a, b): return np.clip((x - a) / max(b - a, 1e-6), 0, 1)

def blur(arr, r):
    """Desenfoque gaussiano de un mapa 2D float 0..1 con Pillow."""
    if r <= 0: return arr
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255

def rgb2hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1); d = mx - mn; dd = np.where(d > 1e-6, d, 1)
    h = np.where(mx == r, ((g - b) / dd) % 6, np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60
    h = np.where(d > 1e-6, h, 0)
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    return h, s, mx

def hsv2rgb(h, s, v):
    h6 = (h % 360) / 60; i = np.floor(h6).astype(int) % 6; f = h6 - np.floor(h6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v]); g = np.choose(i, [t, v, v, q, p, p]); b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], -1)


# ------------------------------------------------------------------ config
def cargar_config(path, revisar_archivos=True):
    if not os.path.exists(path): falla(f'no existe el config {path}')
    with open(path, encoding='utf-8') as f: cfg = json.load(f)
    d = os.path.dirname(os.path.abspath(path)); errores, avisos, faltan = [], [], []
    for k in ('output', 'size', 'clips', 'song', 'title', 'fonts'):
        if k not in cfg: errores.append(f'falta la clave «{k}»')
    if errores: return cfg, errores, avisos, faltan
    cfg['_dir'] = d
    cfg['fps'] = int(cfg.get('fps', 30))
    W, H = cfg['size']
    if W % 2 or H % 2: errores.append('size debe ser par (p. ej. 1920x1080, 3840x2160, 1080x1920)')
    if abs(W / H - 16 / 9) > 0.02 and abs(W / H - 9 / 16) > 0.02: avisos.append('size no es 16:9 ni 9:16')
    cfg['_vertical'] = H > W
    cfg['output'] = rel(d, cfg['output'])
    cfg['work_dir'] = rel(d, cfg.get('work_dir', os.path.join(os.path.dirname(cfg['output']), '_trabajo')))
    # fuentes
    fo = cfg['fonts']
    for k in ('display', 'italic'):
        if k not in fo: errores.append(f'fonts.{k} es obligatoria (ruta a .ttf/.otf)')
        else:
            fo[k] = rel(d, fo[k])
            if not os.path.exists(fo[k]): faltan.append(fo[k])
    ti = cfg['title']
    for k in ('left', 'center', 'right', 'handle'):
        if not ti.get(k): errores.append(f'title.{k} vacío')
    # canción
    so = cfg['song']
    if 'path' not in so: errores.append('song.path es obligatorio')
    else:
        so['path'] = rel(d, so['path'])
        if not os.path.exists(so['path']): faltan.append(so['path'])
    so.setdefault('start', 0.0); so.setdefault('loop_crossfade', 0.30)
    if so['start'] < so['loop_crossfade']:
        errores.append('song.start debe ser ≥ song.loop_crossfade (el final del loop se funde con lo que suena justo antes de start)')
    # sfx
    sx = cfg.setdefault('sfx', {})
    for k in SFX_DB:
        v = sx.get(k, 'synth')
        if v != 'synth':
            v = rel(d, v); sx[k] = v
            if not os.path.exists(v): faltan.append(v)
        else: sx[k] = 'synth'
    if all(sx[k] == 'synth' for k in SFX_DB): avisos.append('SFX sintéticos (placeholder): pon tus propios whoosh/impact/click/pop en «sfx»')
    # clips
    clips = cfg['clips']; fps = cfg['fps']
    if len(clips) < 8: avisos.append(f'solo {len(clips)} planos; el formato pide ~25 (7 con bloques, barridos y una ráfaga)')
    k = 0; vistos = {}
    for i, c in enumerate(clips):
        c.setdefault('id', f'P{i + 1:02d}')
        if 'path' not in c or 'in' not in c or 'frames' not in c:
            errores.append(f'clip {c["id"]}: necesita path, in y frames'); continue
        c['path'] = rel(d, c['path'])
        if not os.path.exists(c['path']): faltan.append(c['path'])
        c['frames'] = int(c['frames'])
        if c['frames'] < 2: errores.append(f'clip {c["id"]}: frames ≥ 2')
        c.setdefault('out', 'cut' if c['frames'] <= 4 else 'blocks')
        if i == len(clips) - 1: c['out'] = c.get('out') if c.get('out') in ('flash', 'cut', 'whip') else 'flash'
        if c['out'] not in TRANS: errores.append(f'clip {c["id"]}: out «{c["out"]}» no es {TRANS}')
        c.setdefault('color', 'auto'); c.setdefault('silhouette', 'out'); c.setdefault('rotate', 0)
        c['a'], c['b'] = k, k + c['frames']; k = c['b']
        t0, t1 = c['in'], c['in'] + c['frames'] / fps
        for (j, (u0, u1)) in vistos.get(c['path'], []):
            if t0 < u1 and u0 < t1: avisos.append(f'clip {c["id"]} repite tramo de {j} (mismo archivo): evita repetir')
        vistos.setdefault(c['path'], []).append((c['id'], (t0, t1)))
    lp = cfg.setdefault('loop', {}); lp.setdefault('frames', 21)
    if clips and 'in' in clips[0] and clips[0]['in'] < lp['frames'] / fps - 1e-6:
        errores.append(f'clip 1: «in» debe ser ≥ {lp["frames"] / fps:.2f} s: el plano final del loop es el mismo clip de 0 a «in»')
    # ráfaga
    run_, mejor = 0, 0
    for c in clips:
        run_ = run_ + 1 if c.get('frames', 99) <= 4 else 0; mejor = max(mejor, run_)
    if mejor < 6: avisos.append('no hay ráfaga (≥ 6 planos seguidos de 2–4 cuadros)')
    nt = k + lp['frames']; cfg['_N'] = nt
    if not 8.5 <= nt / fps <= 12: avisos.append(f'dura {nt / fps:.2f} s; el formato pide ~10 s')
    cfg.setdefault('silhouettes', 'auto'); cfg.setdefault('color', {})
    if revisar_archivos:
        for herr in ('ffmpeg', 'ffprobe'):
            if not shutil.which(herr): errores.append(f'{herr} no está en el PATH')
    return cfg, errores, avisos, faltan


def linea_de_tiempo(cfg):
    fps = cfg['fps']; lp = cfg['loop']['frames']; c0 = cfg['clips'][0]
    shots = [dict(c) for c in cfg['clips']]
    loop = dict(id='LOOP', path=c0['path'], **{'in': c0['in'] - lp / fps}, frames=lp, out='seam', color=c0['color'],
                rotate=c0['rotate'], silhouette='out', a=shots[-1]['b'], b=shots[-1]['b'] + lp, grade_de=0)
    shots.append(loop)
    return shots


def imprimir_tl(cfg, shots):
    fps = cfg['fps']; so = cfg['song']; bpm = so.get('bpm')
    print(f'{"#":>3} {"id":<6} {"cuadros":>9} {"s":>12}  {"salida":<7} clip')
    for i, s in enumerate(shots):
        extra = ''
        if bpm and s['out'] not in ('seam',):
            t = s['b'] / fps + so.get('beat_offset', 0.0); mb = 30.0 / bpm   # medio beat
            dist = (t - so.get('beat_offset', 0.0)) % mb; dist = min(dist, mb - dist)
            if dist * fps > 1.01: extra = f'  (corte a {dist * fps:.1f} cuadros del medio beat)'
        print(f'{i + 1:>3} {s["id"]:<6} {s["a"]:>4}–{s["b"] - 1:<4} {s["a"] / fps:5.2f}–{s["b"] / fps:5.2f}  {s["out"]:<7} '
              f'{os.path.basename(s["path"])} @ {s["in"]:.2f}s{extra}')
    print(f'Total: {shots[-1]["b"]} cuadros = {shots[-1]["b"] / fps:.2f} s a {fps} fps')


# ------------------------------------------------------------------ color
M2020_709 = np.array([[1.6605, -0.5876, -0.0728], [-0.1246, 1.1329, -0.0083], [-0.0182, -0.1006, 1.1187]], np.float32)

def oetf709(x):
    x = np.clip(x, 0, 1); return np.where(x < 0.018, 4.5 * x, 1.099 * np.power(x, 0.45) - 0.099)

def apple_log_lineal(P):
    R0, Rt, c, b, g, d = -0.05641088, 0.01, 47.28711236, 0.00964052, 0.08550479, 0.69336945
    Pt = c * (Rt - R0) ** 2
    return np.where(P >= Pt, np.power(2.0, (P - d) / g) - b, np.sqrt(np.maximum(P, 0) / c) + R0)

def hlg_lineal(E):
    a, b, c = 0.17883277, 0.28466892, 0.55991073; E = np.clip(E, 0, 1)
    return np.where(E <= 0.5, E * E / 3, (np.exp((E - c) / a) + b) / 12)

def hombro_luma(lin, k=0.55, asint=0.93):
    """Rodilla sobre la LUMINANCIA (escala el pixel: no cambia el color). Nada llega a una meseta."""
    y = np.maximum(luma(lin), 1e-6)
    y2 = np.where(y <= k, y, k + (asint - k) * (1 - np.exp(-(y - k) / (asint - k))))
    return lin * (y2 / y)[..., None]

def normaliza(P, modo):
    """Señal del archivo (0..1) → Rec.709 SDR display. Conversión técnica natural, sin look."""
    if modo == 'sdr': return P
    with np.errstate(all='ignore'):
        if modo == 'applelog':
            lin = np.maximum(apple_log_lineal(P), 0) @ M2020_709.T
            lin = np.maximum(lin, 0); lin = lin * (1 + lin / 36.0) / (1 + lin)   # Reinhard extendido (blanco en 6)
        else:   # hlg
            lin = np.maximum(hlg_lineal(P) * 3.0 @ M2020_709.T, 0)
            lin = hombro_luma(lin)
        return np.nan_to_num(oetf709(lin)).astype(np.float32)

def detectar_color(path):
    try:
        out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                              'stream=color_transfer,color_primaries', '-of', 'json', path], capture_output=True, text=True).stdout
        st = (json.loads(out).get('streams') or [{}])[0]
    except Exception: return 'sdr'
    tr = st.get('color_transfer', '')
    if tr == 'arib-std-b67': return 'hlg'
    if tr == 'smpte2084':
        print(f'  aviso: {os.path.basename(path)} es HDR PQ (Dolby Vision/HDR10): expórtalo a SDR o HLG; se trata como SDR')
    return 'sdr'

def modo_color(shot):
    m = shot.get('color', 'auto')
    if m == 'auto': m = detectar_color(shot['path'])
    if m not in ('sdr', 'hlg', 'applelog'): falla(f'color «{m}» de {shot["id"]}: usa auto, sdr, hlg o applelog')
    return m

def medir_grade(img, cfg_color, persona=None):
    """Valores FIJOS por plano (se miden una vez): ganancia, saturación, corrección de piel."""
    Y = luma(img); p50 = float(np.median(Y)); p995 = float(np.percentile(img.max(-1), 99.5))
    target = cfg_color.get('target_mid', 0.40)
    g = float(np.clip(target / max(p50, 1e-3), 0.8, 1.25))
    if p995 * g > 0.92: g = max(0.8, 0.92 / max(p995, 1e-3))
    G = dict(gain=g, sat=float(cfg_color.get('saturation', 1.05)), warmth=float(cfg_color.get('warmth', 0.0)),
             dh=0.0, ds=0.0, labios=float(cfg_color.get('lips_fix', 0.0)) if persona is not None else 0.0)
    if cfg_color.get('skin_fix', True) and persona is not None:
        h, s, v = rgb2hsv(np.clip(img * g, 0, 1)); hh = np.where(h > 180, h - 360, h)
        key = persona * suave(hh, -25, -12) * (1 - suave(hh, 45, 60)) * suave(s, 0.06, 0.12) * suave(v, 0.08, 0.15)
        sel = key > 0.5
        if sel.sum() > 300:
            hm, sm = float(np.median(hh[sel])), float(np.median(s[sel]))
            G['dh'] = float(np.clip(13.0 - hm, -8, 8)) if (hm > 16 or hm < 9) else 0.0
            G['ds'] = max(0.0, 0.42 - sm) * 0.8
    return G

def aplicar_grade(img, G, persona=None, semilla=0):
    out = img * G['gain']                                        # ganancia multiplicativa: el negro se queda en 0
    if G['warmth']:
        w = G['warmth'] * 0.06; m = np.array([1 + w, 1.0, 1 - w], np.float32)
        m = m / (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]); out = out * m
    y = luma(out)[..., None]; out = y + (out - y) * G['sat']
    out = np.clip(out, 0, None)
    if persona is not None and (G['dh'] or G['ds'] or G['labios']):
        pf = persona                                              # ya viene difuminada (pluma), nunca una caja
        h, s, v = rgb2hsv(np.clip(out, 0, 1)); hh = np.where(h > 180, h - 360, h)
        if G['dh'] or G['ds']:
            key = pf * suave(hh, -25, -12) * (1 - suave(hh, 45, 60)) * suave(s, 0.06, 0.12) * suave(v, 0.08, 0.15)
            key = blur(key, 1.5); hh = hh + key * G['dh']; s = np.clip(s + key * G['ds'], 0, 1)
        if G['labios']:                                           # boca rosa/magenta → rojo natural
            w = G['labios'] * pf * suave(hh, -45, -32) * (1 - suave(hh, 6, 14)) * suave(s, 0.18, 0.32)
            w = blur(w, 1.5); hh = hh + w * (13.0 - hh) * 0.6; s = s * (1 - 0.15 * w)
        out = hsv2rgb(hh % 360, s, v)
    # techo: rodilla que escala el pixel (sin quemados, sin cambiar el color), máx 0.92
    mx = out.max(-1); k0, Ct = 0.75, 0.92; M = max(float(np.percentile(mx, 99.99)), Ct)
    nm = np.where(mx > k0, k0 + (mx - k0) * (Ct - k0) / max(M - k0, 1e-6), mx)
    out = out * (nm / np.maximum(mx, 1e-6))[..., None]
    # grano fino solo en luma (1.5 %)
    rng = np.random.default_rng(semilla); gr = rng.normal(0, 0.015, out.shape[:2]).astype(np.float32)
    out = out + (gr * (0.35 + 0.65 * suave(luma(out), 0.02, 0.2)))[..., None]
    return np.clip(out, 0, 1).astype(np.float32)


# ------------------------------------------------------------------ máscaras de persona
class Mascaras:
    def __init__(self, cfg):
        self.modo = None; self.bin = None; self.sesion = None
        pref = cfg['silhouettes']
        if pref == 'off': return
        if pref in ('auto', 'vision') and sys.platform == 'darwin' and shutil.which('swiftc'):
            dst = os.path.join(cfg['work_dir'], 'bin', 'person_mask')
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                try:
                    run(['swiftc', '-O', os.path.join(AQUI, 'person_mask.swift'), '-o', dst], capture_output=True)
                except Exception as e: print('  aviso: no compiló person_mask.swift:', e)
            if os.path.exists(dst): self.modo, self.bin = 'vision', dst
        if self.modo is None and pref in ('auto', 'rembg'):
            try:
                from rembg import new_session, remove   # noqa
                self.sesion = new_session('u2net_human_seg'); self.modo = 'rembg'
            except Exception: pass
        if self.modo is None and pref != 'auto': print(f'  aviso: silhouettes={pref} no disponible')
        print(f'  máscaras de persona: {self.modo or "ninguna → la silueta será destello blanco"}')

    def calcular(self, rutas, outdir):
        """rutas JPG → rutas PNG de máscara (blanco = persona), con caché."""
        if not self.modo or not rutas: return [None] * len(rutas)
        os.makedirs(outdir, exist_ok=True)
        outs = [os.path.join(outdir, os.path.basename(os.path.dirname(r)) + '_' + os.path.splitext(os.path.basename(r))[0] + '.png') for r in rutas]
        pend = [(r, o) for r, o in zip(rutas, outs) if not os.path.exists(o)]
        if self.modo == 'vision':
            args = []
            for r, o in pend:
                tmp = o + '.in.png'; im = Image.open(r).convert('RGB'); im.thumbnail((1280, 1280)); im.save(tmp); args += [tmp, o]
            for k in range(0, len(args), 40): run([self.bin] + args[k:k + 40])
            for a in args[0::2]: os.remove(a)
        else:
            from rembg import remove
            for r, o in pend:
                im = Image.open(r).convert('RGB'); im.thumbnail((1280, 1280))
                remove(im, session=self.sesion, only_mask=True).save(o)
        return outs


def mask_arr(path, W, H, pluma):
    m = Image.open(path).convert('L').resize((W, H), Image.BILINEAR)
    if pluma: m = m.filter(ImageFilter.GaussianBlur(pluma))
    return np.asarray(m).astype(np.float32) / 255


# ------------------------------------------------------------------ cuadros de cada plano
def decodificar(shot, t0, n, fps, W, H, modo):
    rot = {0: '', 90: ',transpose=1', 180: ',hflip,vflip', 270: ',transpose=2'}[int(shot.get('rotate', 0)) % 360]
    mat = ':in_color_matrix=bt2020:in_range=tv:out_range=pc' if modo in ('hlg', 'applelog') else ':out_range=pc'
    vf = f'fps={fps}{rot},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos{mat},crop={W}:{H},format=rgb48le'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{max(t0, 0):.4f}', '-i', shot['path'], '-vf', vf,
                          '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'rgb48le', '-'], stdout=subprocess.PIPE)
    tam = W * H * 6
    for _ in range(n):
        b = p.stdout.read(tam)
        if len(b) < tam: break
        yield normaliza(np.frombuffer(b, np.uint16).reshape(H, W, 3).astype(np.float32) / 65535, modo)
    p.stdout.close(); p.wait()


def preparar_planos(cfg, shots, W, H, MK):
    """Renderiza cada plano (con PRE/POST cuadros de margen) gradeado a JPG. Devuelve rutas por plano."""
    fps = cfg['fps']; work = os.path.join(cfg['work_dir'], f'{W}x{H}'); os.makedirs(work, exist_ok=True)
    grades = {}
    for i, s in enumerate(shots):
        n = s['frames'] + PRE + POST; t0 = s['in'] - PRE / fps; pad = 0
        if t0 < 0: pad = int(round(-t0 * fps)); t0 = 0.0
        modo = modo_color(s); s['_modo'] = modo
        d = os.path.join(work, f'{i:02d}_{s["id"]}'); os.makedirs(d, exist_ok=True)
        sello = json.dumps([s['path'], s['in'], s['frames'], modo, s.get('rotate', 0), cfg['color'], s.get('grade_de'), 3])
        sp = os.path.join(d, 'sello.json')
        lista = lambda: sorted(os.path.join(d, f) for f in os.listdir(d) if f.startswith('f_') and f.endswith('.jpg'))
        if os.path.exists(sp) and open(sp).read() == sello and lista():
            fr = lista(); s['_fr'] = ([fr[0]] * pad + fr + [fr[-1]] * n)[:n]
            print(f'  {s["id"]}: en caché'); continue
        for f in lista(): os.remove(f)
        # medir UNA vez en el cuadro medio del plano (el LOOP usa el grade del plano 1: mismo color al inicio y al final)
        if s.get('grade_de') is not None and s['grade_de'] in grades: G, pmed = grades[s['grade_de']]
        else:
            tm = s['in'] + s['frames'] / fps / 2
            med = next(decodificar(s, tm, 1, fps, W, H, modo))
            pmed = None
            if MK.modo and (cfg['color'].get('skin_fix', True) or cfg['color'].get('lips_fix')):
                tmp = os.path.join(d, 'medio', 'f_medio.jpg'); os.makedirs(os.path.dirname(tmp), exist_ok=True)
                Image.fromarray((med * 255).astype(np.uint8)).save(tmp, quality=92)
                mp = MK.calcular([tmp], os.path.join(d, 'medio'))[0]
                pmed = mask_arr(mp, W, H, pluma=0.006 * max(W, H)) if mp else None
            G = medir_grade(med, cfg['color'], pmed)
        grades[i] = (G, pmed)
        # piel/labios: máscara de persona POR CUADRO (sigue a la persona), suavizada en el tiempo y con pluma
        masks = None
        if MK.modo and (G['dh'] or G['ds'] or G['labios']):
            vd = os.path.join(d, 'vista'); os.makedirs(vd, exist_ok=True); vistas = []
            for j, fr in enumerate(decodificar(s, t0, n - pad, fps, W, H, modo)):
                im = Image.fromarray((np.clip(fr * G['gain'], 0, 1) * 255).astype(np.uint8)); im.thumbnail((1280, 1280))
                pth = os.path.join(vd, f'f_{j:04d}.jpg'); im.save(pth, quality=90); vistas.append(pth)
            masks = MK.calcular(vistas, os.path.join(d, 'mper'))
        pluma = 0.006 * max(W, H); cache = {}
        def per_de(j):
            if not masks: return None
            def m(q):
                q = min(max(q, 0), len(masks) - 1)
                if q not in cache: cache[q] = mask_arr(masks[q], W, H, pluma)
                return cache[q]
            for q in list(cache):
                if q < j - 2: del cache[q]
            return 0.25 * m(j - 1) + 0.5 * m(j) + 0.25 * m(j + 1)
        for j, fr in enumerate(decodificar(s, t0, n - pad, fps, W, H, modo)):
            img = aplicar_grade(fr, G, per_de(j), semilla=1000 + j)
            Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(os.path.join(d, f'f_{j:04d}.jpg'), quality=95)
        fr = lista()
        if not fr: falla(f'no salió ningún cuadro de {s["path"]} desde {t0:.2f}s (¿«in» pasa del final del clip?)')
        open(sp, 'w').write(sello)
        s['_fr'] = ([fr[0]] * pad + fr + [fr[-1]] * n)[:n]
        print(f'  {s["id"]}: {modo}, ganancia {G["gain"]:.2f}, piel Δh {G["dh"]:+.1f}', flush=True)


@lru_cache(maxsize=96)
def _carga(path):
    return np.asarray(Image.open(path).convert('RGB')).astype(np.float32) / 255

def img(s, k):
    i = min(max(k - s['a'] + PRE, 0), len(s['_fr']) - 1)
    return _carga(s['_fr'][i]), s['_fr'][i]


# ------------------------------------------------------------------ transiciones
def eventos(shots):
    """Lista de transiciones con sus rangos de cuadros. Una por corte, más el corte del loop."""
    ev = []
    for o, i in zip(shots[:-1], shots[1:]):
        c, L = o['b'], o['frames']; t = o['out']; e = dict(tipo=t, o=o, i=i, c=c)
        if t == 'blocks':
            sil = min(4, max(2, L // 3)); lead = min(10, max(0, L - sil - 1))
            e.update(b0=c - sil - lead, s0=c - sil, r=c + 2, de=o.get('silhouette', 'out'))
        elif t == 'window': e.update(w0=c - min(8, L - 2))
        elif t == 'light': e.update(s0=max(o['a'], c - 6), s1=max(o['a'], c - 3), l0=c - min(4, L))
        ev.append(e)
    return ev

def bloques(dst, src, rects, W, H):
    out = dst.copy()
    for (x0, y0, x1, y1) in rects:
        X0, Y0, X1, Y1 = int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H)
        out[Y0:Y1, X0:X1] = src[Y0:Y1, X0:X1]
    return out

def blur_h(a, val, W):
    r = int(val / 2160 * W)
    if r < 2: return a
    c = np.cumsum(np.pad(a, ((0, 0), (r, r), (0, 0)), mode='edge'), axis=1, dtype=np.float32)
    return (c[:, 2 * r:] - c[:, :-2 * r])[:, :W] / (2 * r)

def silueta(base, mpath, W, H):
    if mpath is None: return base + (1 - base) * 0.7               # sin máscaras: destello blanco
    m = mask_arr(mpath, W, H, pluma=0.0009 * max(W, H))
    glow = blur(m, 0.012 * max(W, H))
    a = np.clip(m + glow * 0.9, 0, 1)[..., None]
    return base * (1 - a) + a


# ------------------------------------------------------------------ texto
def fuente(path, size):
    try: return ImageFont.truetype(path, int(size))
    except Exception as e: falla(f'no pude abrir la fuente {path}: {e}')

def capa_texto(W, H, txt, font, cx, cy, track=0.0, shear=0.0, acento=None):
    """Capa RGBA recortada: (x, y, array float HxWx4). El punto final puede ir en color de acento."""
    ws = [font.getlength(ch) for ch in txt]; tot = sum(ws) + track * (len(txt) - 1)
    asc, desc = font.getmetrics(); pad = int(font.size * 0.6)
    L = Image.new('RGBA', (int(tot) + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0)); dr = ImageDraw.Draw(L); x = pad
    for i, ch in enumerate(txt):
        col = acento if (acento and i == len(txt) - 1 and ch == '.') else (255, 255, 255, 255)
        dr.text((x, pad), ch, font=font, fill=col); x += ws[i] + track
    if shear:
        w, h = L.size
        L = L.transform((w + int(abs(shear) * h), h), Image.AFFINE, (1, shear, -abs(shear) * h, 0, 1, 0), Image.BICUBIC)
    bb = font.getbbox('H'); capc = pad + (bb[1] + bb[3]) / 2
    return int(round(cx - L.size[0] / 2)), int(round(cy - capc)), L

def preparar_texto(cfg, W, H):
    ti, fo = cfg['title'], cfg['fonts']; v = cfg['_vertical']
    lay = dict(x=[.20, .50, .80], y=.50, handle_y=.90, size=.045, word_width=.27) if v else \
        dict(x=[.19, .50, .82], y=.50, handle_y=.95, size=.0227, word_width=.144)
    lay.update(cfg.get('layout', {}))
    shear = float(fo.get('italic_shear', 0.0)); acento = tuple(ti.get('accent_color', [225, 30, 40])) + (255,)
    for _ in range(12):   # achica si las tres palabras se enciman
        fd = fuente(fo['display'], lay['size'] * W); fi = fuente(fo['italic'], lay['size'] * W * 1.02)
        def track(t): return max(0.0, min(fd.size * 0.35, (lay['word_width'] * W - fd.getlength(t)) / max(len(t) - 1, 1)))
        anchos = [fd.getlength(ti['left']) + track(ti['left']) * (len(ti['left']) - 1), fi.getlength(ti['center']),
                  fd.getlength(ti['right']) + track(ti['right']) * (len(ti['right']) - 1)]
        hueco = min((lay['x'][1] - lay['x'][0]) * W - (anchos[0] + anchos[1]) / 2, (lay['x'][2] - lay['x'][1]) * W - (anchos[1] + anchos[2]) / 2)
        bordes = min(lay['x'][0] * W - anchos[0] / 2, (1 - lay['x'][2]) * W - anchos[2] / 2)
        if hueco > 0.02 * W and bordes > 0.02 * W: break
        lay['size'] *= 0.92; lay['word_width'] *= 0.92
    T = {}
    T['izq'] = capa_texto(W, H, ti['left'], fd, W * lay['x'][0], H * lay['y'], track(ti['left']))
    if ti.get('ghost'): T['fan'] = capa_texto(W, H, ti['ghost'], fd, W * lay['x'][0], H * lay['y'], track(ti['ghost']))
    T['der'] = capa_texto(W, H, ti['right'], fd, W * lay['x'][2], H * lay['y'], track(ti['right']), acento=acento)
    T['cen'] = capa_texto(W, H, ti['center'], fi, W * lay['x'][1], H * lay['y'], shear=shear)
    T['by'] = capa_texto(W, H, ti['handle'], fuente(fo['italic'], lay['size'] * W * 1.1), W * .5, H * lay['handle_y'], shear=shear)
    sc = W / 2160 if not v else H / 2160
    for k in ('cen', 'by'):
        x, y, L = T[k]
        for r in (2, 4, 6):
            pad = int(r * sc * 3); big = Image.new('RGBA', (L.size[0] + 2 * pad, L.size[1] + 2 * pad)); big.alpha_composite(L, (pad, pad))
            T[f'{k}{r}'] = (x - pad, y - pad, big.filter(ImageFilter.GaussianBlur(r * sc)))
    return {k: (x, y, np.asarray(L).astype(np.float32) / 255) for k, (x, y, L) in T.items()}

def sobre(base, capa, alpha=1.0):
    x, y, a = capa; H, W = base.shape[:2]; h, w = a.shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0: return base
    sub = a[y0 - y:y1 - y, x0 - x:x1 - x]; k = sub[..., 3:4] * alpha
    base = base.copy(); base[y0:y1, x0:x1] = base[y0:y1, x0:x1] * (1 - k) + sub[..., :3] * k
    return base

def texto(base, k, T, N):
    if k >= N - 8: k = N - k                    # sale al final como entró: el cuadro 0 empata con el último
    by = {1: ('by6', .3), 2: ('by4', .5), 3: ('by4', .7), 4: ('by2', .85), 5: ('by2', .95)}
    cen = {3: ('cen4', .25), 4: ('cen4', .5), 5: ('cen2', .75)}
    der = {3: .3, 4: 0, 5: .4, 6: 0}
    if k >= 1: base = sobre(base, T[by[k][0]] if k in by else T['by'], by[k][1] if k in by else 1)
    if k >= 3: base = sobre(base, T[cen[k][0]] if k in cen else T['cen'], cen[k][1] if k in cen else 1)
    if k >= 3 and der.get(k, 1.0): base = sobre(base, T['der'], der.get(k, 1.0))
    if k in (5, 7) and 'fan' in T: base = sobre(base, T['fan'], .3)
    if k >= 8: base = sobre(base, T['izq'])
    return base


# ------------------------------------------------------------------ cuadro final
def plano_de(shots, k):
    for s in shots:
        if s['a'] <= k < s['b']: return s
    return shots[-1]

def cuadro(k, shots, EV, M, T, W, H, N):
    s = plano_de(shots, k); base, _ = img(s, k); sil = None
    for e in EV:
        t, c, o, i = e['tipo'], e['c'], e['o'], e['i']
        if t == 'blocks':
            if e['b0'] <= k < e['s0']:
                rnd = random.Random(c * 100 + (k - e['b0']) // 2)
                base = bloques(base, img(i, k)[0], rnd.sample(RECTS, 1 if rnd.random() < .6 else 2), W, H)
            if e['s0'] <= k < c:
                rnd = random.Random(c * 7 + (k - e['s0']) // 2)
                base = bloques(base, img(i, k)[0], rnd.sample(RECTS, 1), W, H)
                sil = M.get(((o if e['de'] == 'out' else i)['id'], k), 'flash')
            if c <= k < e['r']:
                rnd = random.Random(c * 13 + k)
                base = bloques(base, img(o, k)[0], [RECTS[0] if k - c < 1 else rnd.choice(RECTS)], W, H)
        elif t == 'window' and e['w0'] <= k < c:
            base = bloques(base, img(i, k)[0], [(0, 0, .4, .45)], W, H)
        elif t == 'whip':
            if c - len(WHIP_OUT) <= k < c: base = blur_h(base, WHIP_OUT[k - (c - len(WHIP_OUT))], W)
            if c <= k < c + len(WHIP_IN): base = blur_h(base, WHIP_IN[k - c], W)
        elif t == 'light':
            if e['s0'] <= k < e['s1']: sil = M.get((o['id'], k), 'flash')
            if e['l0'] <= k < c:
                x = np.linspace(0, 1, W, dtype=np.float32)[None, :, None]
                cx = -.1 + 1.2 * (k - e['l0']) / max(c - e['l0'] - 1, 1)
                base = base + (1 - base) * np.exp(-((x - cx) / .22) ** 2) * .95
        elif t == 'flash' and c - 3 <= k < c:
            base = base + (1 - base) * [.55, .75, .6][k - (c - 3)]
    base = texto(base, k, T, N)
    if sil is not None: base = silueta(base, None if sil == 'flash' else sil, W, H)
    return base

def preparar_mascaras(shots, EV, MK, cfg, W, H):
    ped = []
    for e in EV:
        if e['tipo'] == 'blocks': ped += [((e['o'] if e['de'] == 'out' else e['i']), k) for k in range(e['s0'], e['c'])]
        if e['tipo'] == 'light': ped += [(e['o'], k) for k in range(e['s0'], e['s1'])]
    rutas = [img(s, k)[1] for s, k in ped]
    ms = MK.calcular(rutas, os.path.join(cfg['work_dir'], f'{W}x{H}', 'mascaras'))
    return {(s['id'], k): (m if m else 'flash') for (s, k), m in zip(ped, ms)}


# ------------------------------------------------------------------ audio
def decodifica_audio(path, t0, dur, af=None):
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{max(t0, 0):.4f}', '-t', f'{dur:.4f}', '-i', path]
    if af: cmd += ['-af', af]
    cmd += ['-ac', '2', '-ar', str(SR), '-f', 'f32le', '-']
    a = np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, np.float32).reshape(-1, 2).copy()
    n = int(round(dur * SR))
    return np.pad(a, ((0, max(0, n - len(a))), (0, 0)))[:n]

def sfx_sintetico(tipo, sem=0):
    rng = np.random.default_rng(sem)
    if tipo == 'whoosh':
        n = int(0.40 * SR); t = np.linspace(0, 1, n); x = rng.normal(0, 1, n)
        x = np.convolve(x, np.ones(24) / 24, 'same'); env = np.sin(np.pi * t ** 0.7) ** 3
    elif tipo == 'impact':
        n = int(0.6 * SR); t = np.arange(n) / SR
        x = np.sin(2 * np.pi * (60 * t - 18 * t * t)) * np.exp(-t * 7) + rng.normal(0, .5, n) * np.exp(-t * 60); env = 1
    elif tipo == 'click':
        n = int(0.03 * SR); t = np.arange(n) / SR; x = rng.normal(0, 1, n); env = np.exp(-t * 300)
    else:   # pop
        n = int(0.06 * SR); t = np.arange(n) / SR; x = np.sin(2 * np.pi * (900 * t - 4000 * t * t)); env = np.exp(-t * 60)
    y = (x * env).astype(np.float32); y /= max(np.abs(y).max(), 1e-6)
    return np.stack([y, y], -1)

def rms_pico(a, win=0.1):
    w = max(int(win * SR), 1); e = np.convolve((a ** 2).mean(-1), np.ones(w) / w, 'same')
    return float(np.sqrt(e.max()))

def armar_audio(cfg, shots, EV, dst):
    fps, so = cfg['fps'], cfg['song']; N = shots[-1]['b']; T = N / fps; xf = so['loop_crossfade']; S = so['start']
    intro = float(so.get('intro_until', 0.0)); idb = float(so.get('intro_db', -10.0)); lp = so.get('intro_lowpass_hz')
    full = decodifica_audio(so['path'], S - xf, T + xf)
    filt = decodifica_audio(so['path'], S - xf, T + xf, af=f'lowpass=f={lp},lowpass=f={lp}' if lp else None)
    tt = np.arange(len(full)) / SR - xf                                   # tiempo del video (negativo = antes de start)
    if intro > 0:                                                         # entra baja/filtrada y explota en intro_until
        w = np.clip((intro - tt) / 0.12, 0, 1)[:, None]
        proc = full * (1 - w) + filt * w * 10 ** (idb / 20)
    else: proc = full
    n0 = int(round(xf * SR)); bed = proc[n0:n0 + int(round(T * SR))].copy()
    # loop: el final se funde (potencia constante) con lo que suena justo antes de start → el corte no se oye
    nx = n0; u = np.linspace(0, 1, nx)[:, None]
    bed[-nx:] = bed[-nx:] * np.cos(u * np.pi / 2) + proc[:nx] * np.sin(u * np.pi / 2)
    base = rms_pico(bed[int(min(intro, T / 2) * SR):]) or 0.1
    sx = cfg['sfx']; gains = dict(SFX_DB, **cfg.get('sfx_db', {})); banco = {}
    for tipo in SFX_DB:
        banco[tipo] = sfx_sintetico(tipo) if sx[tipo] == 'synth' else decodifica_audio(sx[tipo], 0, 3.0)
        banco[tipo] = banco[tipo][:np.nonzero(np.abs(banco[tipo]).max(-1) > 1e-4)[0].max() + 1] if np.abs(banco[tipo]).max() > 0 else banco[tipo]
    mix = bed.copy(); nev = 0
    poner = [(e['c'] + off, tipo) for e in EV for (tipo, off) in SFX_POR_TRANS.get(e['tipo'], [])]
    poner.append((3, 'pop'))                                               # entrada del texto
    for (kf, tipo) in poner:
        y = banco[tipo] * (base * 10 ** (gains[tipo] / 20) / max(rms_pico(banco[tipo]), 1e-6))
        i0 = int(max(kf, 0) / fps * SR); i1 = min(i0 + len(y), len(mix))
        if i1 > i0: mix[i0:i1] += y[:i1 - i0]; nev += 1
    crudo = dst + '.crudo.wav'; escribe_wav(crudo, mix)
    # master a −14 LUFS (2 pasadas de loudnorm, pico real −1 dBTP)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', crudo, '-af', 'loudnorm=I=-14:TP=-1:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    m = json.loads(r[r.rindex('{'):r.rindex('}') + 1])
    af = (f'loudnorm=I=-14:TP=-1:LRA=11:measured_I={m["input_i"]}:measured_TP={m["input_tp"]}:measured_LRA={m["input_lra"]}:'
          f'measured_thresh={m["input_thresh"]}:offset={m["target_offset"]}:linear=true,aresample={SR}')
    run(['ffmpeg', '-v', 'error', '-y', '-i', crudo, '-af', af, '-ar', str(SR), '-c:a', 'pcm_s16le', dst]); os.remove(crudo)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', dst, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    lufs = [l for l in r.splitlines() if l.strip().startswith('I:')]
    print(f'  audio: {nev} SFX, master {lufs[-1].strip() if lufs else "?"} (meta −14 LUFS)')

def escribe_wav(path, a):
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype('<i2').tobytes())


# ------------------------------------------------------------------ salida
def encoder(out, W, H, fps, audio, final, desde=0.0, dur=None):
    a_in = ['-ss', f'{desde:.4f}'] + (['-t', f'{dur:.4f}'] if dur else []) + ['-i', audio]
    v = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '16' if final else '20', '-pix_fmt', 'yuv420p'] + (['-tune', 'grain'] if final else [])
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-']
                            + a_in + ['-map', '0:v', '-map', '1:a'] + v +
                            ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
                             '-c:a', 'aac', '-b:a', '320k', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)

def hoja(cfg, frames, shots, EV, M, T, W, H, N, dst):
    tw = 960 if not cfg['_vertical'] else 405; th = int(tw * H / W)
    ims = []
    ref = cfg.get('reference_frame')
    if ref:
        ref = rel(cfg['_dir'], ref)
        if os.path.exists(ref):
            r = Image.open(ref).convert('RGB'); r = r.resize((tw, int(tw * r.size[1] / r.size[0]))).crop((0, 0, tw, th)); ims.append(('REF', r))
    for k in frames:
        fr = cuadro(k, shots, EV, M, T, W, H, N)
        ims.append((f'c{k}', Image.fromarray((np.clip(fr, 0, 1) * 255).astype(np.uint8)).resize((tw, th))))
    cols = 2 if not cfg['_vertical'] else 4; rows = (len(ims) + cols - 1) // cols
    S = Image.new('RGB', (tw * cols, th * rows), (20, 20, 20)); d = ImageDraw.Draw(S)
    for j, (lab, im) in enumerate(ims):
        x, y = (j % cols) * tw, (j // cols) * th; S.paste(im, (x, y)); d.text((x + 8, y + 6), lab, fill=(255, 255, 0))
    S.save(dst, quality=88); print('hoja:', dst)

def cuadros_clave(EV, N):
    ks = [6]
    for e in EV:
        t = e['tipo']
        if t == 'blocks': ks += [e['b0'] + 1 if e['b0'] + 1 < e['s0'] else e['s0'], e['c'] - 1]
        elif t == 'whip': ks.append(e['c'] - 2)
        elif t == 'light': ks.append(e['c'] - 2)
        elif t == 'window': ks.append(e['c'] - 2)
        if len(ks) >= 9: break
    ks += [N - 4, N - 1, 0]
    return sorted(set(max(0, min(N - 1, k)) for k in ks))


def main():
    ap = argparse.ArgumentParser(description='Edit corto de título con loop perfecto (estilo «WINTER. <Lugar> EDITION.»).',
                                 epilog='Flujo: --check → --still → --sample 5 → final. Ver references/config.md.')
    ap.add_argument('config', help='config JSON (ver assets/config_ejemplo.json)')
    ap.add_argument('--check', action='store_true', help='valida el config e imprime la línea de tiempo; no renderiza')
    ap.add_argument('--no-files', action='store_true', help='con --check: no exige que existan clips, canción y fuentes')
    ap.add_argument('--still', nargs='?', const='auto', metavar='C1,C2,...', help='hoja JPG de cuadros (auto = cuadros clave)')
    ap.add_argument('--sample', type=float, metavar='SEG', help='renderiza solo SEG segundos a media resolución (con audio)')
    ap.add_argument('--from', dest='desde', type=float, default=0.0, metavar='SEG', help='con --sample: segundo de inicio')
    ap.add_argument('--preview', action='store_true', help='todo el video a media resolución')
    ap.add_argument('--scale', type=float, help='escala de resolución (por defecto 0.5 en sample/preview/still, 1 en final)')
    a = ap.parse_args()

    cfg, errores, avisos, faltan = cargar_config(a.config, revisar_archivos=not a.no_files)
    for x in avisos: print('aviso:', x)
    if errores:
        for x in errores: print('ERROR:', x)
        sys.exit(1)
    if faltan and not a.no_files:
        for x in faltan: print('falta archivo:', x)
        sys.exit(1)
    shots = linea_de_tiempo(cfg)
    if a.check:
        imprimir_tl(cfg, shots)
        print('config OK' + (f' (estructura; {len(faltan)} archivos por poner)' if faltan else '')); return

    fps = cfg['fps']; N = shots[-1]['b']
    final = not (a.sample or a.preview or a.still)
    sc = a.scale or (1.0 if final else 0.5)
    W, H = (int(round(cfg['size'][0] * sc / 2)) * 2, int(round(cfg['size'][1] * sc / 2)) * 2)
    os.makedirs(cfg['work_dir'], exist_ok=True); os.makedirs(os.path.dirname(cfg['output']) or '.', exist_ok=True)
    print(f'{N} cuadros ({N / fps:.2f} s) a {W}x{H}')
    MK = Mascaras(cfg)
    preparar_planos(cfg, shots, W, H, MK)
    EV = eventos(shots); M = preparar_mascaras(shots, EV, MK, cfg, W, H); T = preparar_texto(cfg, W, H)
    base, _ = os.path.splitext(cfg['output'])
    if a.still:
        ks = cuadros_clave(EV, N) if a.still == 'auto' else [int(x) for x in a.still.split(',')]
        hoja(cfg, ks, shots, EV, M, T, W, H, N, base + '_hoja.jpg'); return
    audio = os.path.join(cfg['work_dir'], 'audio_master.wav'); armar_audio(cfg, shots, EV, audio)
    k0, k1 = 0, N
    if a.sample:
        k0 = int(round(a.desde * fps)); k1 = min(N, k0 + int(round(a.sample * fps))); dst = base + f'_muestra_{a.desde:g}s.mp4'
    elif a.preview: dst = base + '_preview.mp4'
    else: dst = cfg['output']
    p = encoder(dst, W, H, fps, audio, final, k0 / fps, (k1 - k0) / fps if a.sample else None)
    for k in range(k0, k1):
        p.stdin.write((np.clip(cuadro(k, shots, EV, M, T, W, H, N), 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
        if k % 50 == 0: print('  cuadro', k, flush=True)
    p.stdin.close(); p.wait(); print('listo:', dst)


if __name__ == '__main__':
    main()
