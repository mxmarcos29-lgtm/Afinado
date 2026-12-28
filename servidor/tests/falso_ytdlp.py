"""Faz de conta que é o yt-dlp: gera áudio e vídeo de verdade, sem internet."""

import json
import os
import subprocess
import sys

a = sys.argv[1:]
alvo = a[-1]
CATALOGO = {
    "aaaaaaaaaaa": ("Trio da Serra - Amanheceu no Sertão (Clipe Oficial)", "Trio da Serra", 40),
    "bbbbbbbbbbb": ("Lua Cheia | Banda Maré (Ao Vivo)", "Banda Maré", 60),
    "ccccccccccc": ("Forró do Portão - Os Três do Balão", "OsTresDoBalaoVEVO", 90),
    "ddddddddddd": ("Lua Cheia - KARAOKÊ", "Karaokê Brasil", 62),
    "eeeeeeeeeee": ("Show completo 2024", "Banda Maré", 7200),
}
if alvo.startswith("ytsearch"):
    print(json.dumps({"entries": [{"id": i, "title": t, "channel": c, "duration": d} for i, (t, c, d) in CATALOGO.items()]}))
    sys.exit()
video = alvo.split("v=")[1]
if video not in CATALOGO:
    sys.stderr.write("ERROR: [youtube] Video unavailable\n")
    sys.exit(1)
t, c, d = CATALOGO[video]
if "-J" in a:
    print(json.dumps({"title": t, "channel": c, "duration": d}))
    sys.exit()
saida = a[a.index("-o") + 1]
print("PROG  50.0%", flush=True)
ff = ["ffmpeg", "-y", "-loglevel", "error"]
if "/som." in saida:
    real = os.environ.get("FALSO_SOM")
    ent = ["-i", real] if real else ["-f", "lavfi", "-i", f"sine=220:duration={min(d, 5)}"]
    subprocess.run([*ff, *ent, "-ac", "2", "-c:a", "libopus", saida.replace("%(ext)s", "webm")], check=True)
    subprocess.run([*ff, "-f", "lavfi", "-i", "gradients=s=640x360:c0=0x1d3b2a:c1=0xc9682b:x0=0:y0=0:x1=640:y1=360:d=1",
                    "-frames:v", "1", saida.replace("%(ext)s", "jpg")], check=True)
else:
    subprocess.run([*ff, "-f", "lavfi", "-i", f"gradients=s=640x360:c0=0x16324f:c1=0xd96c2c:n=2:speed=0.02:d={min(d, 5) if not os.environ.get('FALSO_SOM') else d}:r=12",
                    "-pix_fmt", "yuv420p", "-c:v", "libvpx", "-deadline", "realtime", "-b:v", "400k", saida.replace("%(ext)s", "webm")], check=True)
print("PROG 100.0%", flush=True)
