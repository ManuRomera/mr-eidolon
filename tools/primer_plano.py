#!/usr/bin/env python3
"""Primeros planos de las escenas (mejora habitual MR, igual que en MR- La reputación del señor Castiñeira): recorta los objetos
que quedan delante de los personajes (mesas, consolas, camas, barandillas…) y los pone como baldosa por encima de las fichas,
para que una figura colocada detrás quede tapada por ellos.
1) profundidad: mapa de Depth Anything V2 de cada fondo → Trabajo EIDOLON/img/profundidad/<escena>.png
2) recorte: dentro de cada zona marcada a mano queda solo lo que está MÁS CERCA de la cámara que el suelo donde se pondría la figura
   (punto de referencia detrás del objeto), así el borde sigue la silueta real. Salida assets/foreground/<escena>.webp (tamaño de
   la escena, transparente salvo el objeto) + content/primer-plano.json; build_foundry.py crea la baldosa a elevación 0,5.
3) prueba <carpeta>: composición de control con figuras delante y detrás.
Entorno: «Trabajo CASTINEIRA/venv-profundidad» (torch, transformers, opencv, scipy).
Uso: "/Volumes/Datos_Dock/FoundryVTT/Trabajo CASTINEIRA/venv-profundidad/bin/python" tools/primer_plano.py profundidad|recorte|prueba [carpeta] [escenas]"""
import json, re, ast, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

R = Path(__file__).resolve().parent.parent
TRAB = Path("/Volumes/Datos_Dock/FoundryVTT/Trabajo EIDOLON")
ESC = R / "assets" / "scenes"
DEP = TRAB / "img" / "profundidad"
OUT = R / "assets" / "foreground"
MOD = "mr-eidolon"
STAGE = ast.literal_eval(re.search(r"^STAGE = (\{.*?^\})", (R / "tools" / "build_foundry.py").read_text(), re.S | re.M).group(1))

# escena -> lista de (zona [(x,y)…] en fracciones de la imagen, punto de suelo detrás del objeto (x,y), margen de profundidad,
#   base = altura (fracción) del borde delantero del objeto sobre el suelo: lo que queda por debajo no se recorta y es la línea
#   con la que el módulo ordena las fichas (pies por encima de la base = detrás del objeto; por debajo = delante))
PRIMER_PLANO = {
    "s03": [([(0.15, 0.36), (0.92, 0.36), (0.92, 0.66), (0.15, 0.66)], (0.3, 0.4), -0.03, 0.63)],
    "s04": [([(0.03, 0.43), (0.9, 0.43), (0.9, 0.86), (0.03, 0.86)], (0.92, 0.55), 0.04, 0.82)],
    "s05": [([(0.1, 0.44), (0.3, 0.47), (0.43, 0.5), (0.43, 0.62), (0.41, 0.69), (0.39, 0.8), (0.1, 0.8)], (0.55, 0.55), 0.04, 0.76),
            ([(0.43, 0.42), (0.5, 0.42), (0.5, 0.6), (0.43, 0.63)], (0.55, 0.55), 0.04, 0.62), ([(0, 0.5), (0.24, 0.5), (0.24, 1), (0, 1)], (0.3, 0.7), 0.04, 0.99)],
    "s07": [([(0.58, 0.35), (1, 0.35), (1, 1), (0.58, 1)], (0.55, 0.62), 0.04, 0.99)],
    "s09": [([(0, 0.45), (0.2, 0.45), (0.2, 0.74), (0, 0.74)], (0.22, 0.6), 0.04, 0.72), ([(0.82, 0.45), (1, 0.45), (1, 0.74), (0.82, 0.74)], (0.8, 0.6), 0.04, 0.72)],
    "s10": [([(0, 0.45), (0.27, 0.45), (0.27, 1), (0, 1)], (0.3, 0.6), 0.04, 0.99), ([(0.8, 0.45), (1, 0.45), (1, 1), (0.8, 1)], (0.75, 0.6), 0.04, 0.99)],
    "s12": [([(0.25, 0.44), (0.75, 0.44), (0.75, 0.75), (0.25, 0.75)], (0.8, 0.55), 0.03, 0.72)],
    "s13": [([(0.3, 0.48), (0.7, 0.48), (0.7, 0.74), (0.3, 0.74)], (0.75, 0.62), 0.01, 0.72)],
    "s14": [([(0, 0.42), (0.36, 0.42), (0.36, 0.84), (0, 0.84)], (0.4, 0.7), 0.04, 0.82)],
    "s16": [([(0.02, 0.18), (0.85, 0.18), (0.85, 0.76), (0.02, 0.76)], (0.9, 0.62), 0.03, 0.75)],
}

def profundidad(solo=None):
    import torch
    from transformers import pipeline
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    pipe = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Base-hf", device=dev)
    DEP.mkdir(parents=True, exist_ok=True)
    for f in sorted(ESC.glob("s[0-9][0-9].webp")):
        if solo and f.stem not in solo: continue
        im = Image.open(f).convert("RGB")
        d = pipe(im)["predicted_depth"]
        d = torch.nn.functional.interpolate(d[None] if d.dim() == 3 else d[None, None], size=im.size[::-1], mode="bicubic")[0, 0].cpu().numpy()
        d = (d - d.min()) / (d.max() - d.min() + 1e-9)
        Image.fromarray((d * 65535).astype(np.uint16)).save(DEP / f"{f.stem}.png")
        print("profundidad", f.stem, flush=True)


def pendiente_suelo(d, img):
    """Pendiente (profundidad por fila) del suelo: en el suelo la profundidad crece hacia abajo de forma regular y en las caras
    verticales casi no cambia. Mediana del gradiente vertical en la mitad baja donde crece."""
    H = d.shape[0]
    gy = np.gradient(d, axis=0)[int(max(STAGE[img]["eye"], 0.5) * H):]
    g = gy[gy > 1e-5]
    return float(np.median(g)) if g.size else 0.0


def mascara(img, zona, ref, margen, base):
    import cv2
    from scipy import ndimage
    d = np.asarray(Image.open(DEP / f"{img}.png")).astype(np.float32) / 65535.0
    H, W = d.shape
    poly = np.zeros((H, W), np.uint8)
    cv2.fillPoly(poly, [np.array([[x * W, y * H] for x, y in zona], np.int32)], 1)
    poly[int(base * H) + 1:] = 0                      # bajo la base solo hay suelo de delante: no tapa a nadie
    rx, ry = int(ref[0] * W), int(ref[1] * H)
    suelo = float(np.median(d[max(0, ry - 6):ry + 2, max(0, rx - 10):rx + 10]))
    # El suelo se acerca a la cámara fila a fila: un umbral fijo (el del punto de referencia) dejaba dentro el suelo de delante, que
    # luego cortaba los pies de las fichas. Recta del suelo d = suelo + pendiente·(y − ry), y por encima de ry el umbral de siempre.
    filas = np.arange(H, dtype=np.float32)[:, None]
    # Margen negativo: sin recta (objetos bajos, como los catres, que la recta se come; vale si no hay suelo libre en la zona).
    plano = suelo if margen < 0 else np.maximum(suelo, suelo + pendiente_suelo(d, img) * (filas - ry))
    margen = abs(margen)
    m = (poly > 0) & (d > plano + margen)             # Depth Anything: valor alto = cerca
    m = ndimage.binary_opening(m, iterations=2)
    m = ndimage.binary_closing(m, iterations=4)
    m = ndimage.binary_fill_holes(m)
    lab, n = ndimage.label(m)                         # fuera las islas pequeñas
    if n:
        tam = ndimage.sum(m, lab, range(1, n + 1))
        m = np.isin(lab, 1 + np.where(tam > 0.002 * H * W)[0])
    return m


def recorte(solo=None):
    """Un webp por objeto, recortado a su silueta, y content/primer-plano.json: escena → [{src, x, y, w, h, base}] (fracciones)."""
    OUT.mkdir(parents=True, exist_ok=True)
    js = R / "content" / "primer-plano.json"
    datos = json.loads(js.read_text()) if js.exists() else {}
    datos = {k: v for k, v in datos.items() if isinstance(v, list)}
    for img, objetos in PRIMER_PLANO.items():
        if solo and img not in solo: continue
        for viejo in list(OUT.glob(f"{img}-*.webp")) + [OUT / f"{img}.webp"]:
            if viejo.exists(): viejo.unlink()
        im = Image.open(ESC / f"{img}.webp").convert("RGBA"); W, H = im.size
        datos[img] = []
        for n, (zona, ref, margen, base) in enumerate(objetos):
            m = mascara(img, zona, ref, margen, base)
            if not m.any(): print("VACÍO", img, n); continue
            a = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
            pieza = im.copy(); pieza.putalpha(a)
            x0, y0, x1, y1 = a.getbbox()
            pieza.crop((x0, y0, x1, y1)).save(OUT / f"{img}-{n + 1}.webp", "WEBP", quality=88, method=6)
            datos[img].append({"src": f"modules/{MOD}/assets/foreground/{img}-{n + 1}.webp", "x": x0 / W, "y": y0 / H, "w": (x1 - x0) / W,
                               "h": (y1 - y0) / H, "base": base})
            print("recorte", f"{img}-{n + 1}", f"{m.mean() * 100:.1f} %", flush=True)
    json.dump(datos, open(js, "w"), ensure_ascii=False, indent=1)


def prueba(carpeta, solo=None):
    """Fondo + figuras (fórmula de Dirección: alto = (pies − eye)·H) en las anclas y una DETRÁS de cada objeto, ordenadas con los
    objetos por altura de pies / base, como hace el módulo en Foundry. A la derecha, los recortes sobre verde."""
    out = Path(carpeta); out.mkdir(parents=True, exist_ok=True)
    figs = [Image.open(TRAB / "img" / "figuras" / f"{n}.png").convert("RGBA") for n in ("pj01", "pj02", "pj05", "rafi")]
    figs = [f.crop(f.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()) for f in figs]
    todos = json.loads((R / "content" / "primer-plano.json").read_text())
    for img in PRIMER_PLANO:
        if solo and img not in solo: continue
        bg = Image.open(ESC / f"{img}.webp").convert("RGBA"); W, H = bg.size; eye = STAGE[img]["eye"]
        pieza = lambda p: Image.open(R / p["src"].removeprefix(f"modules/{MOD}/")).convert("RGBA")
        puntos = [tuple(r) for _z, r, _m, _b in PRIMER_PLANO[img]] + [tuple(a) for a in STAGE[img]["anchors"]]
        capas = [(p["base"], "p", p) for p in todos[img]] + [(y, "f", (x, y, k)) for k, (x, y) in enumerate(sorted(puntos, key=lambda a: a[1]))]
        verde = Image.new("RGBA", (W, H), (90, 140, 90, 255))
        for _e, tipo, v in sorted(capas, key=lambda c: c[0]):
            if tipo == "p":
                pos = (round(v["x"] * W), round(v["y"] * H)); bg.alpha_composite(pieza(v), pos); verde.alpha_composite(pieza(v), pos)
            else:
                x, y, k = v; f = figs[k % len(figs)]; h = max(10, round((y - eye) * H)); w = round(f.width * h / f.height)
                bg.alpha_composite(f.resize((w, h)), (round(x * W - w / 2), round(y * H - h)))
        hoja = Image.new("RGB", (1920, 540)); hoja.paste(bg.convert("RGB").resize((960, 540)), (0, 0)); hoja.paste(verde.convert("RGB").resize((960, 540)), (960, 0))
        hoja.save(out / f"{img}.jpg", quality=82)


if __name__ == "__main__":
    accion = sys.argv[1]; solo = sys.argv[2].split(",") if len(sys.argv) > 2 and accion != "prueba" else None
    if accion == "profundidad": profundidad(solo)
    elif accion == "recorte": recorte(solo)
    else: prueba(sys.argv[2], sys.argv[3].split(",") if len(sys.argv) > 3 else None)
