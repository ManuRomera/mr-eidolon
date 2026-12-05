#!/usr/bin/env python3
"""Banda sonora de EIDOLON a partir de grabaciones con licencia libre (créditos en NOTICE.md):
música de Sergey Cheremisinov (Free Music Archive, CC BY 4.0 y CC BY-NC 4.0) y efectos de Freesound (CC BY 4.0 y CC0).
Todo pasa por el mismo master de «cinta» y los efectos comparten la misma sala metálica, para que suene a una sola banda.
La música suena entera con fundido circular de 6 s (sin hueco, nada de bucles cortos), loudnorm −26 LUFS en dos pasadas.
Fuentes en «Trabajo EIDOLON/audio-fuentes» (cheremisinov/<clave>.mp3 + lista.tsv; freesound/<clave>.mp3 + lista.tsv + cortes.json).
Uso: python3 tools/banda.py [clave ...]   (p. ej. musica/nido sfx/alarma)"""
import json, subprocess, sys
from pathlib import Path
import numpy as np

R = Path(__file__).resolve().parent.parent
SRC = Path("/Volumes/Datos_Dock/FoundryVTT/Trabajo EIDOLON/audio-fuentes")
OUT = R / "assets" / "audio"
SR = 48000
CINTA = "highpass=f=30,lowpass=f=16000,acompressor=threshold=-20dB:ratio=2:attack=15:release=250"
SALA = "aecho=0.8:0.4:23|61:0.16|0.08"   # pasillo de metal, corto y seco

MUSICA = [l.split("\t")[0] for l in (SRC / "cheremisinov" / "lista.tsv").read_text().splitlines() if l.strip()]
# efectos: clave → [inicio s, duración s o null = entero]
EFECTOS = json.loads((SRC / "freesound" / "cortes.json").read_text())


def lee(ruta, ini=0.0, dur=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(ini)] + (["-t", str(dur)] if dur else []) + ["-i", str(ruta), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


def fundidos(x, a=0.005, b=0.08):
    n, na, nb = len(x), int(a * SR), int(b * SR)
    x[:na] *= np.linspace(0, 1, na)[:, None]
    x[n - nb:] *= np.linspace(1, 0, nb)[:, None]
    return x


def bucle(x, xf=6.0):
    """Fundido circular de potencia constante: la cola se funde con el arranque y el archivo empieza donde acaba."""
    n = int(xf * SR)
    t = np.linspace(0, np.pi / 2, n)[:, None]
    return np.concatenate([x[-n:] * np.cos(t) + x[:n] * np.sin(t), x[n:-n]])


def recorta_silencio(x, umbral=-50):
    sonido = np.where(np.abs(x).max(axis=1) > 10 ** (umbral / 20))[0]
    return x[sonido[0]: sonido[-1] + 1] if len(sonido) else x


def escribe(x, destino, es_bucle, filtro):
    destino.parent.mkdir(parents=True, exist_ok=True)
    ln = "loudnorm=I=-26:TP=-2:LRA=11" if es_bucle else "loudnorm=I=-18:TP=-1.5"
    if es_bucle:   # ganancia fija medida antes: la dinámica de loudnorm daría un salto de volumen en la costura
        med = subprocess.run(["ffmpeg", "-v", "info", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", f"{filtro},{ln}:print_format=json",
                              "-f", "null", "-"], input=x.astype(np.float32).tobytes(), capture_output=True).stderr.decode()
        i = med.rindex("{"); m = json.loads(med[i:med.index("}", i) + 1])
        ln += (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
               f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-af", f"{filtro},{ln}", "-ar", "48000", "-c:a", "libopus", "-b:a", "96k", str(destino)],
                   input=x.astype(np.float32).tobytes(), check=True)
    print("hecho", destino.relative_to(R), f"{len(x) / SR:.0f} s")


def construir(clave):
    carpeta, nombre = clave.split("/")
    if carpeta == "musica":
        return escribe(bucle(recorta_silencio(lee(SRC / "cheremisinov" / f"{nombre}.mp3"))), OUT / f"{clave}.ogg", True, CINTA)
    ini, dur = EFECTOS[nombre]
    x = np.concatenate([fundidos(lee(SRC / "freesound" / f"{nombre}.mp3", ini, dur), 0.003, 0.25), np.zeros((int(0.5 * SR), 2), np.float32)])
    escribe(x, OUT / f"{clave}.ogg", False, f"{CINTA},{SALA}")


TODO = [f"musica/{k}" for k in MUSICA] + [f"sfx/{k}" for k in EFECTOS]
if __name__ == "__main__":
    for clave in sys.argv[1:] or TODO:
        construir(clave)
