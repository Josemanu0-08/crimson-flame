# Crimson Flame · Eye to Heart — hecho en Python (PyScript / MicroPython)
#
# La escena (una sola vez, el corazón se queda al final):
#   1. Un ojo hecho de letras ASCII (iris marrón claro) mira y parpadea.
#   2. La cámara se mete dentro de la pupila.
#   3. Desde la oscuridad suben llamas carmesí.
#   4. Las llamas se apagan fuera y siguen ardiendo dentro: se forma un corazón de fuego que late.
#   5. Si mensaje.txt tiene texto (y ya ha llegado su fecha), aparece debajo del corazón.
import math
import random
from pyscript import document, window
from pyscript.ffi import create_proxy

GLYPHS = "ABCDEFGHJKLMNOPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789@#$%&*+=?"
MAX_HEAT = 36

# Línea de tiempo (segundos)
T_ZOOM = 3.0        # empieza a meterse en el ojo
T_ZOOM_END = 5.4    # dentro de la pupila
T_FIRE = 4.9        # empiezan las llamas
T_FORM = 7.4        # las llamas empiezan a formar el corazón
T_FORM_END = 10.6   # corazón formado (se queda)

canvas = document.getElementById("c")
ctx = canvas.getContext("2d")
msg_el = document.getElementById("msg")

PALETTE = []
PAL_INDEX = {}


def color_id(r, g, b):
    r = max(0, min(255, int(r) // 20 * 20))
    g = max(0, min(255, int(g) // 20 * 20))
    b = max(0, min(255, int(b) // 20 * 20))
    key = "#{:02x}{:02x}{:02x}".format(r, g, b)
    i = PAL_INDEX.get(key)
    if i is None:
        if len(PALETTE) >= 254:
            return 1
        PALETTE.append(key)
        i = len(PALETTE)
        PAL_INDEX[key] = i
    return i


FIRE_RGB = [
    (40, 0, 6), (70, 0, 10), (105, 0, 16), (140, 4, 24), (178, 10, 34),
    (220, 20, 60), (255, 46, 80), (255, 90, 110), (255, 140, 140), (255, 196, 176), (255, 240, 225),
]
FIRE_IDS = [color_id(*c) for c in FIRE_RGB]
LEVEL = [min(len(FIRE_RGB) - 1, h * len(FIRE_RGB) // (MAX_HEAT + 1)) for h in range(MAX_HEAT + 1)]


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def eye_color(u, v):
    """Color del ojo en (u, v) (u de -1 a 1 a lo ancho) o None si está fuera de los párpados."""
    lid = 0.56 * (1 - u * u)
    if lid <= 0 or abs(v) > lid:
        return None
    r = math.sqrt(u * u + v * v)
    ang = math.atan2(v, u)
    streak = 0.82 + 0.18 * math.sin(ang * 23) * math.sin(ang * 7 + 1)
    gu, gv = u + 0.13, v + 0.12
    if gu * gu + gv * gv < 0.06 * 0.06:            # reflejo de luz
        return (255, 250, 240)
    if r < 0.13:                                   # pupila
        return (34, 20, 12)
    if r < 0.44:                                   # iris marrón claro, ámbar junto a la pupila
        t = (r - 0.13) / 0.31
        if t < 0.35:
            c = mix((255, 206, 122), (226, 164, 86), t / 0.35)
        else:
            c = mix((208, 154, 98), (150, 100, 60), (t - 0.35) / 0.65)
        return (c[0] * streak, c[1] * streak, c[2] * streak)
    if r < 0.47:                                   # aro oscuro del iris
        return (88, 54, 30)
    edge = abs(v) / lid                            # blanco del ojo, sombreado
    shade = 1 - 0.5 * edge * edge - 0.3 * (u * u)
    if v < 0:
        shade -= 0.1 * edge
    shade = max(0.25, shade)
    return (228 * shade, 222 * shade, 212 * shade)


# Tablas de colores del ojo precalculadas (así el zoom es rápido)
GLINT_ID = color_id(255, 250, 240)
PUPIL_ID = color_id(34, 20, 12)
RING_ID = color_id(88, 54, 30)
IRIS_LUT = []
for sb in range(8):
    s = 0.64 + 0.36 * (sb + 0.5) / 8
    row_ = []
    for ib in range(32):
        t = ib / 31
        if t < 0.35:
            c = mix((255, 206, 122), (226, 164, 86), t / 0.35)
        else:
            c = mix((208, 154, 98), (150, 100, 60), (t - 0.35) / 0.65)
        row_.append(color_id(c[0] * s, c[1] * s, c[2] * s))
    IRIS_LUT.append(row_)
SCLERA_LUT = [color_id(228 * (0.25 + 0.75 * k / 15), 222 * (0.25 + 0.75 * k / 15),
                       212 * (0.25 + 0.75 * k / 15)) for k in range(16)]


def heart_light(x, y):
    """Dentro del corazón: luz 0..1 (más luz arriba a la izquierda). Fuera: -1."""
    a = x * x + y * y - 1
    if a * a * a - x * x * y * y * y > 0:
        return -1.0
    light = max(0.0, 1 - math.sqrt((x + 0.45) ** 2 + (y - 0.55) ** 2) / 1.6)
    edge = min(1.0, math.sqrt(x * x + (y - 0.1) ** 2) / 1.25)
    return max(0.0, min(1.0, 0.35 + 0.65 * light - 0.35 * edge * edge))


W = H = 0
cols = rows = 0
cw = ch = 10.0
EYE = []
heat = bytearray(0)
floor_heat = bytearray(0)    # calor mínimo de cada celda del corazón (0 fuera)
inside = bytearray(0)
glyph = bytearray(0)
cell_col = bytearray(0)
cell_char = bytearray(0)
ZEROS = b""
SPACES = b""
source = []
COOL = 2.0
t0 = [None]


def resize(*args):
    global W, H, cols, rows, cw, ch, EYE, heat, floor_heat, inside, glyph
    global cell_col, cell_char, ZEROS, SPACES, source, COOL
    dpr = window.devicePixelRatio or 1
    W = window.innerWidth
    H = window.innerHeight
    canvas.width = int(W * dpr)
    canvas.height = int(H * dpr)
    canvas.style.width = str(W) + "px"
    canvas.style.height = str(H) + "px"
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    size = 12 if W >= 700 else 9
    ctx.font = "bold {}px ui-monospace, Consolas, 'Courier New', monospace".format(size)
    cw = ctx.measureText("M").width
    ch = size * 1.08
    cols = min(200, int(W / cw) + 1)
    rows = min(130, int(H / ch) + 1)
    n = cols * rows
    heat = bytearray(n)
    floor_heat = bytearray(n)
    inside = bytearray(n)
    glyph = bytearray(n)
    cell_col = bytearray(n)
    cell_char = bytearray(n)
    ZEROS = bytes(n)
    SPACES = b" " * cols
    for i in range(n):
        glyph[i] = ord(GLYPHS[int(random.random() * len(GLYPHS))])

    # Ojo: coordenadas de cada celda en "unidades de ojo" (se dividen por el zoom al dibujar)
    cx, cy = W / 2, H / 2
    eye_a = min(W * 0.46, H * 0.9)
    EYE = []
    for gy in range(rows):
        v = ((gy + 0.5) * ch - cy) / eye_a
        for gx in range(cols):
            u = ((gx + 0.5) * cw - cx) / eye_a
            ang = math.atan2(v, u)
            s = 0.82 + 0.18 * math.sin(ang * 23) * math.sin(ang * 7 + 1)
            EYE.append((u, v, math.sqrt(u * u + v * v), min(7, int((s - 0.64) / 0.36 * 8))))

    # Corazón: algo por encima del centro para dejar sitio al mensaje
    hs = min(W * 0.40, H * 0.30)
    hx, hy = W / 2, H * 0.44
    for gy in range(rows):
        for gx in range(cols):
            x = ((gx + 0.5) * cw - hx) / hs
            y = -((gy + 0.5) * ch - hy) / hs + 0.12
            k = heart_light(x, y)
            if k >= 0:
                i = gy * cols + gx
                inside[i] = 1
                floor_heat[i] = int(MAX_HEAT * (0.42 + 0.45 * k))
    msg_el.style.top = str(int(hy + hs * 1.05 + 10)) + "px"

    # Fuente de las llamas: toda la parte de abajo, más fuerte en el centro
    source = []
    for x in range(cols):
        d = (x - cols / 2) / (cols * 0.55)
        source.append(0.55 + 0.45 * math.exp(-d * d * 2))
    COOL = 2 * MAX_HEAT / (rows * 0.8) + 1


def ease(t):
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3 - 2 * t)


def clamp01(t):
    return 0.0 if t < 0 else (1.0 if t > 1 else t)


def step_fire(src, m):
    """Avanza el fuego un fotograma. src: fuerza de las llamas de abajo; m: 0..1 cuánto se ha formado el corazón."""
    rnd = random.random
    base = (rows - 1) * cols
    for x in range(cols):
        h = int(source[x] * src * (0.7 + rnd() * 0.45) * MAX_HEAT)
        heat[base + x] = MAX_HEAT if h > MAX_HEAT else h
    out_cool = int(m * 7)
    for y in range(rows - 1):
        row = y * cols
        below = row + cols
        k = COOL * (1.4 if y < rows * 0.4 else 1.0)
        for x in range(cols):
            sx = x + int(rnd() * 2.6 - 1.3)
            if sx < 0:
                sx = 0
            elif sx >= cols:
                sx = cols - 1
            i = row + x
            h = heat[below + sx] - int(rnd() * k)
            if inside[i]:
                f = int(floor_heat[i] * m + rnd() * 7 - 3)
                if h < f:
                    h = f
            elif out_cool:
                h -= out_cool
            heat[i] = MAX_HEAT if h > MAX_HEAT else (h if h > 0 else 0)


def draw(t):
    cell_col[:] = ZEROS

    # 1-2. El ojo (parpadea y luego la cámara se mete en la pupila)
    if t < T_ZOOM_END:
        open_ = 1.0
        b = t - 1.5
        if 0 < b < 0.32:
            open_ = max(0.06, abs(b - 0.16) / 0.16)
        z = 1.0
        if t > T_ZOOM:
            e = clamp01((t - T_ZOOM) / (T_ZOOM_END - T_ZOOM))
            z = math.exp(e * e * math.log(70))
        iz = 1 / z
        iv = iz / open_
        i = -1
        for (u0, v0, r0, sb) in EYE:
            i += 1
            u = u0 * iz
            v = v0 * iv
            lid = 0.56 * (1 - u * u)
            if lid <= 0 or (v if v > 0 else -v) > lid:
                continue
            gu = u + 0.13
            gv = v + 0.12
            if gu * gu + gv * gv < 0.0036:
                col = GLINT_ID
            else:
                r = r0 * iz
                if r < 0.13:
                    col = PUPIL_ID
                elif r < 0.44:
                    col = IRIS_LUT[sb][int((r - 0.13) * 100)]
                elif r < 0.47:
                    col = RING_ID
                else:
                    edge = (v if v > 0 else -v) / lid
                    shade = 1 - 0.5 * edge * edge - 0.3 * u * u - (0.1 * edge if v < 0 else 0)
                    col = SCLERA_LUT[max(0, min(15, int((shade - 0.25) / 0.75 * 15)))]
            cell_col[i] = col
            cell_char[i] = glyph[i]

    # 3-4. Las llamas y el corazón
    m = ease((t - T_FORM) / (T_FORM_END - T_FORM))
    if t >= T_FIRE:
        src = clamp01((t - T_FIRE) / 0.9) * (1 - m)
        step_fire(src, m)
        for _ in range(len(glyph) // 50 + 1):
            glyph[int(random.random() * len(glyph))] = ord(GLYPHS[int(random.random() * len(GLYPHS))])
        for i in range(len(heat)):
            h = heat[i]
            if h > 2:
                cell_col[i] = FIRE_IDS[LEVEL[h]]
                cell_char[i] = 46 if h < 7 else (58 if h < 11 else glyph[i])

    # Latido una vez formado el corazón
    beat = 1.0
    if m >= 1:
        bt = t - T_FORM_END
        beat = 1 + 0.04 * (math.sin(bt * 2 * math.pi * 1.1) ** 16) \
                 + 0.02 * (math.sin(bt * 2 * math.pi * 1.1 - 0.6) ** 16)

    ctx.fillStyle = "#040003"
    ctx.fillRect(0, 0, W, H)
    ctx.save()
    hy = H * 0.44
    ctx.translate(W / 2, hy)
    ctx.scale(beat, beat)
    ctx.translate(-W / 2, -hy)
    if m > 0:
        ctx.shadowColor = "rgba(220,20,60,0.85)"
        ctx.shadowBlur = 4 + 10 * m * (beat - 1) / 0.04
    ctx.textBaseline = "top"
    for gy in range(rows):
        base = gy * cols
        lines = {}
        for gx in range(cols):
            c = cell_col[base + gx]
            if c:
                line = lines.get(c)
                if line is None:
                    line = bytearray(SPACES)
                    lines[c] = line
                line[gx] = cell_char[base + gx]
        py = gy * ch
        for c, line in lines.items():
            ctx.fillStyle = PALETTE[c - 1]
            ctx.fillText(str(line, "ascii"), 0, py)
    ctx.restore()

    # 5. Mensaje (si lo hay)
    if MESSAGE and t > T_FORM_END + 0.4 and "show" not in msg_el.className:
        msg_el.classList.add("show")


# ---------- Mensaje de mensaje.txt ----------
def load_message():
    try:
        with open("mensaje.txt") as f:
            raw = f.read()
    except Exception:
        return ""
    date = ""
    lines = []
    for line in raw.split("\n"):
        s = line.strip()
        if s.startswith("#"):
            continue
        if s.lower().startswith("fecha:"):
            date = s[6:].strip()
            continue
        lines.append(line.rstrip())
    text = "\n".join(lines).strip()
    if text and date:
        today = str(window.Date.new().toLocaleDateString("sv-SE"))  # AAAA-MM-DD, hora local
        if today < date:
            return ""
    return text


MESSAGE = load_message()
msg_el.textContent = MESSAGE

last = [0.0]


def frame(ts):
    now = ts / 1000
    if now - last[0] >= 1 / 30:
        last[0] = now
        if t0[0] is None:
            t0[0] = now
        draw(now - t0[0])
    window.requestAnimationFrame(frame_proxy)


frame_proxy = create_proxy(frame)
window.onresize = create_proxy(resize)
resize()
document.getElementById("loading").remove()
window.requestAnimationFrame(frame_proxy)
