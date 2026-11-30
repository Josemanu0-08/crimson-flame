# Crimson Flame · Eye to Heart — un ojo en ASCII que se transforma en un corazón.
# Hecho en Python (PyScript / MicroPython), dibujado como texto en un canvas.
#
# Cómo funciona:
#   * La pantalla es una rejilla de caracteres (columnas x filas).
#   * Calculamos qué celdas forman el OJO (párpados, iris azul y dorado, pupila, brillo)
#     y qué celdas forman el CORAZÓN (tonos carmesí con luz arriba a la izquierda).
#   * Cada carácter es una "partícula" con una casilla en el ojo y otra en el corazón.
#     Las emparejamos por ángulo alrededor del centro para que el viaje sea suave.
#   * Una línea de tiempo en bucle: ojo (parpadea) -> se transforma girando -> corazón
#     (late) -> vuelve a ser ojo.
import math
import random
from pyscript import document, window
from pyscript.ffi import create_proxy

GLYPHS = "ABCDEFGHJKLMNOPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789@#$%&*+=?"

canvas = document.getElementById("c")
ctx = canvas.getContext("2d")

W = H = 0
cols = rows = 0
cw = ch = 10.0
CX = CY = 0.0
P = []            # partículas: [ex, ey, hx, hy, eye_color, heart_color, char, delay]
PALETTE = []      # colores (hex) usados
PAL_INDEX = {}
cell_char = bytearray(0)
cell_col = bytearray(0)
SPACES = b""
t0 = [None]


def color_id(r, g, b):
    """Reduce el color a pasos de 24 y devuelve su índice en la paleta (1..255)."""
    r = max(0, min(255, int(r) // 24 * 24))
    g = max(0, min(255, int(g) // 24 * 24))
    b = max(0, min(255, int(b) // 24 * 24))
    key = "#{:02x}{:02x}{:02x}".format(r, g, b)
    i = PAL_INDEX.get(key)
    if i is None:
        if len(PALETTE) >= 254:
            return 1
        PALETTE.append(key)
        i = len(PALETTE)
        PAL_INDEX[key] = i
    return i


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (lerp(c1[0], c2[0], t), lerp(c1[1], c2[1], t), lerp(c1[2], c2[2], t))


def eye_color(u, v):
    """u, v en unidades del ojo (u: -1..1 a lo ancho). Devuelve color o None si está fuera."""
    lid = 0.56 * (1 - u * u)          # párpados en forma de almendra
    if lid <= 0 or abs(v) > lid:
        return None
    r = math.sqrt(u * u + v * v)
    ang = math.atan2(v, u)
    streak = 0.85 + 0.15 * math.sin(ang * 23) * math.sin(ang * 7 + 1)
    # brillo (reflejo de luz)
    gu, gv = u + 0.13, v + 0.12
    if gu * gu + gv * gv < 0.06 * 0.06:
        return (255, 250, 240)
    if r < 0.13:                       # pupila
        return (55, 36, 20)
    if r < 0.44:                       # iris: dorado dentro, azul fuera
        t = (r - 0.13) / 0.31
        if t < 0.45:
            c = mix((255, 214, 96), (240, 150, 40), t / 0.45)
        else:
            c = mix((110, 185, 255), (50, 110, 225), (t - 0.45) / 0.55)
        return (c[0] * streak, c[1] * streak, c[2] * streak)
    if r < 0.47:                       # aro oscuro del iris
        return (30, 55, 120)
    # blanco del ojo, más oscuro hacia los bordes y bajo el párpado de arriba
    edge = abs(v) / lid
    shade = 1 - 0.5 * edge * edge - 0.3 * (u * u)
    if v < 0:
        shade -= 0.1 * edge
    shade = max(0.25, shade)
    return (215 * shade, 222 * shade, 240 * shade)


def heart_color(x, y):
    """x, y en unidades del corazón (y hacia arriba). Color carmesí o None."""
    a = x * x + y * y - 1
    if a * a * a - x * x * y * y * y > 0:
        return None
    # luz arriba a la izquierda, sombra abajo a la derecha
    light = 0.55 + 0.45 * max(0.0, 1 - math.sqrt((x + 0.45) ** 2 + (y - 0.55) ** 2) / 1.6)
    edge = min(1.0, math.sqrt(x * x + (y - 0.1) ** 2) / 1.25)
    k = light * (1 - 0.45 * edge * edge)
    return (255 * k, 30 * k + 10, 70 * k + 8)


def build():
    """Calcula las celdas del ojo y del corazón y empareja las partículas."""
    global P
    random.seed(11)
    aspect = ch / cw
    # tamaño del ojo: ancho de media pantalla larga
    eye_a = min(W * 0.44, H * 0.95)               # semiancho en píxeles
    heart_s = min(H * 0.30, W * 0.36)             # radio del corazón en píxeles
    eye, heart = [], []
    for gy in range(rows):
        py = (gy + 0.5) * ch - CY
        for gx in range(cols):
            px = (gx + 0.5) * cw - CX
            c = eye_color(px / eye_a, py / eye_a)
            if c:
                eye.append((px, py, color_id(c[0], c[1], c[2])))
            c = heart_color(px / heart_s, -(py / heart_s) + 0.12)
            if c:
                heart.append((px, py, color_id(c[0], c[1], c[2])))
    if not eye or not heart:
        P = []
        return
    n = max(len(eye), len(heart))

    def pad(lst):
        lst = list(lst)
        while len(lst) < n:
            lst.append(lst[int(random.random() * len(lst))])
        return lst

    def by_angle(item):
        return (math.atan2(item[1], item[0]), item[0] * item[0] + item[1] * item[1])

    eye = pad(eye)
    heart = pad(heart)
    eye.sort(key=by_angle)
    heart.sort(key=by_angle)
    P = []
    for i in range(n):
        e = eye[i]
        h = heart[i]
        P.append([e[0], e[1], h[0], h[1], e[2], h[2],
                  ord(GLYPHS[int(random.random() * len(GLYPHS))]), random.random() * 0.35])


def resize(*args):
    global W, H, cols, rows, cw, ch, CX, CY, cell_char, cell_col, SPACES
    dpr = window.devicePixelRatio or 1
    W = window.innerWidth
    H = window.innerHeight
    canvas.width = int(W * dpr)
    canvas.height = int(H * dpr)
    canvas.style.width = str(W) + "px"
    canvas.style.height = str(H) + "px"
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    size = 11 if W >= 700 else 8
    ctx.font = "bold {}px ui-monospace, Consolas, 'Courier New', monospace".format(size)
    cw = ctx.measureText("M").width
    ch = size * 1.08
    cols = min(220, int(W / cw))
    rows = min(120, int(H / ch))
    CX = cols * cw / 2
    CY = rows * ch / 2 + ch * 2
    cell_char = bytearray(cols * rows)
    cell_col = bytearray(cols * rows)
    global ZEROS
    ZEROS = bytes(cols * rows)
    SPACES = b" " * cols
    build()


def ease(t):
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3 - 2 * t)


# Línea de tiempo (segundos) del bucle
EYE_HOLD = 3.6
MORPH = 2.6
HEART_HOLD = 4.6
ZEROS = b""


def state(t):
    """Devuelve (progreso hacia el corazón 0..1 sin delays, apertura del ojo, latido)."""
    t = t % (EYE_HOLD + MORPH + HEART_HOLD + MORPH)
    open_ = 1.0
    if t < EYE_HOLD:
        # parpadeo a mitad
        b = t - EYE_HOLD * 0.55
        if 0 < b < 0.32:
            open_ = abs(b - 0.16) / 0.16
        return 0.0, max(0.08, open_), 1.0, t
    t -= EYE_HOLD
    if t < MORPH:
        return t / MORPH, 1.0, 1.0, 0
    t -= MORPH
    if t < HEART_HOLD:
        s = math.sin(t * 2 * math.pi * 1.15)
        beat = 1 + 0.045 * (s ** 16) + 0.02 * (math.sin(t * 2 * math.pi * 1.15 - 0.6) ** 16)
        return 1.0, 1.0, beat, 0
    t -= HEART_HOLD
    return 1 - t / MORPH, 1.0, 1.0, 0


def render(now):
    if t0[0] is None:
        t0[0] = now
    t = now - t0[0]
    prog, open_, beat, _ = state(t)
    going_back = prog < 1 and (t % (EYE_HOLD + MORPH + HEART_HOLD + MORPH)) > EYE_HOLD + MORPH

    cell_col[:] = ZEROS

    # Un poco de "vida": algunos caracteres cambian en cada fotograma
    for _ in range(len(P) // 40 + 1):
        p = P[int(random.random() * len(P))]
        p[6] = ord(GLYPHS[int(random.random() * len(GLYPHS))])

    inv_cw = 1 / cw
    inv_ch = 1 / ch
    for p in P:
        if prog <= 0:
            e = 0.0
        elif prog >= 1:
            e = 1.0
        else:
            # cada partícula sale con su pequeño retraso
            d = p[7] if not going_back else 0.35 - p[7]
            e = ease((prog * 1.35) - d)
        if e <= 0:
            x = p[0]
            y = p[1] * open_
            col = p[4]
        elif e >= 1:
            x = p[2]
            y = p[3]
            col = p[5]
        else:
            x = lerp(p[0], p[2], e)
            y = lerp(p[1], p[3], e)
            # giro en espiral durante el viaje
            sw = math.sin(e * math.pi) * 0.7
            cs = math.cos(sw)
            sn = math.sin(sw)
            x, y = x * cs - y * sn, x * sn + y * cs
            col = p[5] if e > 0.5 else p[4]
        gx = int((x + CX) * inv_cw)
        gy = int((y + CY) * inv_ch)
        if 0 <= gx < cols and 0 <= gy < rows:
            k = gy * cols + gx
            cell_col[k] = col
            cell_char[k] = p[6]

    # Dibujo: una cadena por fila y color (mucho más rápido que letra a letra)
    ctx.fillStyle = "#050106"
    ctx.fillRect(0, 0, W, H)
    ctx.textBaseline = "top"
    # El latido amplía todo el dibujo desde el centro (así no quedan huecos)
    ctx.save()
    ctx.translate(CX, CY)
    ctx.scale(beat, beat)
    ctx.translate(-CX, -CY)
    if beat > 1.01:
        ctx.shadowColor = "rgba(220,20,60,0.8)"
        ctx.shadowBlur = 12 * (beat - 1) / 0.045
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


last = [0.0]


def frame(ts):
    now = ts / 1000
    if now - last[0] >= 1 / 30:
        last[0] = now
        render(now)
    window.requestAnimationFrame(frame_proxy)


frame_proxy = create_proxy(frame)


def restart(evt):
    t0[0] = None


canvas.onclick = create_proxy(restart)
window.onresize = create_proxy(resize)
resize()
document.getElementById("loading").remove()
window.requestAnimationFrame(frame_proxy)
