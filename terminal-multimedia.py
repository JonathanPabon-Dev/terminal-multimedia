#!/usr/bin/env python3
"""
TERMINAL-MULTIMEDIA - reproductor de musica para terminal con visualizador.

Requisitos:  ffmpeg (incluye ffprobe), python3, numpy, sounddevice
Uso:         python3 terminal-multimedia.py              (usa el directorio configurado)
             python3 terminal-multimedia.py ~/Otra ...   (carpetas/archivos, solo esta sesion)
Config:      tecla 'c' dentro de la app  ->  ~/.config/terminal-multimedia/config.json
"""
import curses
import json
import os
import random
import subprocess
import sys
import threading
import time

import numpy as np
import sounddevice as sd

APP = "terminal-multimedia"
SR = 44100
CH = 1024          # frames por bloque de audio
FFT_N = 2048       # ventana de analisis
EXT = (".mp3", ".flac", ".wav", ".ogg", ".opus", ".m4a", ".aac", ".wma")
BLOCKS = " ▁▂▃▄▅▆▇█"
MODES = ["BARS", "MIRROR", "WAVE"]

CFG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), APP)
CFG_FILE = os.path.join(CFG_DIR, "config.json")


# ------------------------------------------------------------ configuracion
def default_music_dir():
    for d in ("~/Music", "~/Música", "~"):
        if os.path.isdir(os.path.expanduser(d)):
            return d
    return "~"


def load_cfg():
    cfg = {"music_dir": default_music_dir()}
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("music_dir"), str):
            cfg["music_dir"] = data["music_dir"]
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    try:
        os.makedirs(CFG_DIR, exist_ok=True)
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


def collect(args):
    out = []
    for a in args:
        a = os.path.expanduser(a)
        if os.path.isdir(a):
            for root, _, files in os.walk(a):
                for f in sorted(files):
                    if f.lower().endswith(EXT):
                        out.append(os.path.join(root, f))
        elif os.path.isfile(a):
            out.append(a)
    return out


def match_tracks(tracks, query):
    """Devuelve (índice de playlist, ruta) para los títulos coincidentes."""
    query = query.casefold()
    return [
        (index, path) for index, path in enumerate(tracks)
        if query in os.path.splitext(os.path.basename(path))[0].casefold()
    ]


def list_music_folders(path):
    """Lista las carpetas visibles de primer nivel de una biblioteca musical."""
    root = os.path.expanduser(path)
    try:
        names = sorted(
            (name for name in os.listdir(root)
             if not name.startswith(".") and os.path.isdir(os.path.join(root, name))),
            key=str.casefold,
        )
    except OSError:
        return []
    return [os.path.join(root, name) for name in names]


def list_loose_tracks(root):
    """Lista el audio suelto de la raíz, sin entrar en las carpetas."""
    base = os.path.expanduser(root)
    try:
        names = sorted(os.listdir(base), key=str.casefold)
    except OSError:
        return []
    return [os.path.join(base, name) for name in names
            if not name.startswith(".") and name.lower().endswith(EXT)
            and os.path.isfile(os.path.join(base, name))]


def collect_selected_folders(folders):
    """Reúne audio de varias carpetas, sin repetir pistas superpuestas."""
    tracks, seen = [], set()
    for folder in folders:
        for track in collect([folder]):
            if track not in seen:
                tracks.append(track)
                seen.add(track)
    return tracks


def build_folder_tree(folder, selected_files):
    """Return a visible, recursively sorted tree of directories and audio files."""
    entries = []
    for root, dirs, files in os.walk(folder):
        dirs.sort(key=str.casefold)
        depth = os.path.relpath(root, folder).count(os.sep)
        if root != folder:
            entries.append(("dir", depth, root, os.path.basename(root), None))
        for name in sorted(files, key=str.casefold):
            path = os.path.join(root, name)
            if name.lower().endswith(EXT):
                entries.append(("file", depth, path, name, path in selected_files))
    return entries


def flatten_folder_rows(folders, expanded, selected_files, loose_root=None, loose=()):
    """Flatten folder picker rows and expanded per-folder audio trees."""
    rows = []
    if loose_root and loose:
        marked = selected_files.get(loose_root, set())
        rows.extend(("file_loose", -1, path, os.path.basename(path), path in marked)
                    for path in loose)
    for index, folder in enumerate(folders):
        rows.append(("folder", index, folder, os.path.basename(folder), index in expanded))
        if index in expanded:
            rows.extend(("tree_" + kind, index, path, name, marked)
                        for kind, _, path, name, marked in
                        build_folder_tree(folder, selected_files.get(folder, set())))
    return rows


def set_folder_state(folder, marked, selected_files):
    """Marca o desmarca una carpeta junto con todos sus archivos."""
    selected_files[folder] = set(collect([folder])) if marked else set()


def toggle_selected_file(folder, path, selected_files):
    """Marca o desmarca un archivo dentro de su carpeta."""
    files = selected_files.setdefault(folder, set())
    if path in files:
        files.remove(path)
    else:
        files.add(path)


def collect_marked_tracks(folders, selected_files):
    """Reúne solo los archivos marcados de los grupos indicados, en orden."""
    tracks, seen = [], set()
    for folder in folders:
        for track in sorted(selected_files.get(folder, set())):
            if track not in seen:
                tracks.append(track)
                seen.add(track)
    return tracks


def probe(path):
    try:
        o = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=10).stdout.strip()
        return float(o)
    except Exception:
        return 0.0


# ------------------------------------------------------------------ audio
class Player:
    def __init__(self, tracks):
        self.tracks = tracks
        self.idx = 0
        self.start = 0.0
        self.pos = 0.0
        self.duration = 0.0
        self.paused = False
        self.volume = 0.8
        self.muted = False
        self.selected_folders = []
        self.selected_files = {}
        self.restart = False
        self.quit = False
        self.buf = np.zeros(FFT_N, dtype=np.float32)
        self._probed = -1
        threading.Thread(target=self.run, daemon=True).start()

    # ---- controles (llamados desde la UI) ----
    def load(self, tracks):
        """Reemplaza la lista de reproduccion (tracks debe traer al menos 1)."""
        self.idx = 0
        self.start = 0.0
        self.pos = 0.0
        self.duration = 0.0
        self.paused = False
        self._probed = -1
        self.tracks = tracks
        self.restart = True

    def toggle(self):
        self.paused = not self.paused

    def jump(self, d):
        self.idx = (self.idx + d) % len(self.tracks)
        self.start = 0.0
        self.paused = False
        self.restart = True

    def seek(self, d):
        t = max(0.0, self.pos + d)
        if self.duration:
            t = min(t, max(self.duration - 1, 0))
        self.start = t
        self.restart = True

    def vol(self, d):
        self.volume = min(1.0, max(0.0, self.volume + d))

    def shuffle(self):
        cur = self.tracks[self.idx]
        random.shuffle(self.tracks)
        self.idx = self.tracks.index(cur)

    # ---- hilo de audio ----
    def spawn(self):
        tracks = self.tracks
        idx = self.idx % len(tracks)
        path = tracks[idx]
        if self._probed != idx:
            self.duration = probe(path)
            self._probed = idx
        self.pos = self.start
        return subprocess.Popen(
            ["ffmpeg", "-v", "quiet", "-ss", str(self.start), "-i", path,
             "-vn", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def run(self):
        stream = sd.OutputStream(samplerate=SR, channels=2,
                                 dtype="float32", blocksize=CH)
        stream.start()
        need = CH * 2 * 4
        while not self.quit:
            if not self.tracks:                 # sin pistas: esperar
                self.buf *= 0.9
                time.sleep(0.1)
                continue
            proc = self.spawn()
            ended = False
            while not self.quit and not self.restart:
                if self.paused:
                    self.buf *= 0.9
                    time.sleep(0.03)
                    continue
                raw = proc.stdout.read(need)
                if len(raw) < need:
                    ended = True
                    break
                d = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)
                self.buf = np.concatenate((self.buf[CH:], d.mean(axis=1)))
                v = 0.0 if self.muted else self.volume
                stream.write(np.ascontiguousarray(d * v))
                self.pos += CH / SR
            proc.kill()
            proc.wait()
            if self.restart:
                self.restart = False
            elif ended:
                self.idx = (self.idx + 1) % len(self.tracks)
                self.start = 0.0
        stream.stop()
        stream.close()


# ------------------------------------------------------------ visualizador
class Viz:
    def __init__(self):
        self.nb = 0
        self.levels = None
        self.win = np.hanning(FFT_N).astype(np.float32)

    def _setup(self, nb):
        freqs = np.fft.rfftfreq(FFT_N, 1 / SR)
        edges = np.logspace(np.log10(40), np.log10(16000), nb + 1)
        self.edges = np.searchsorted(freqs, edges)
        self.levels = np.zeros(nb)
        self.nb = nb

    def update(self, buf, nb):
        if nb != self.nb:
            self._setup(nb)
        mag = np.abs(np.fft.rfft(buf * self.win)) / (FFT_N / 4)
        db = 20 * np.log10(mag + 1e-7)
        vals = np.empty(nb)
        for i in range(nb):
            lo = self.edges[i]
            hi = max(self.edges[i + 1], lo + 1)
            vals[i] = db[lo:hi].max()
        vals = np.clip((vals + 75) / 60 + np.linspace(0, 0.12, nb), 0, 1)
        self.levels = np.maximum(vals, self.levels * 0.82)  # ataque rapido, caida suave
        return self.levels


# ------------------------------------------------------------------ UI
PAL = []


def init_colors():
    global PAL
    curses.start_color()
    curses.use_default_colors()
    cols = [27, 33, 39, 45, 51] if curses.COLORS >= 256 else [4, 4, 6, 6, 6]
    for i, c in enumerate(cols):
        curses.init_pair(i + 1, c, -1)
    curses.init_pair(10, 214 if curses.COLORS >= 256 else 3, -1)  # acento ambar
    curses.init_pair(11, 244 if curses.COLORS >= 256 else 7, -1)  # tenue
    PAL = [curses.color_pair(i + 1) for i in range(len(cols))]


def colr(ratio):
    return PAL[min(len(PAL) - 1, int(ratio * len(PAL)))]


def put(win, y, x, s, attr=0):
    h, w = win.getmaxyx()
    if 0 <= y < h and 0 <= x < w:
        try:
            win.addstr(y, x, s[:max(0, w - x - 1)], attr)
        except curses.error:
            pass


def fmt(t):
    t = int(max(t, 0))
    hours, remainder = divmod(t, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def draw_bars(win, y0, vh, w, lev):
    for i, l in enumerate(lev):
        x = 2 + i * 3
        u = int(l * vh * 8)
        full, frac = u // 8, u % 8
        for r in range(min(full, vh)):
            put(win, y0 + vh - 1 - r, x, "██", colr(r / vh) | curses.A_BOLD)
        if frac and full < vh:
            put(win, y0 + vh - 1 - full, x, BLOCKS[frac] * 2, colr(full / vh))


def draw_mirror(win, y0, vh, w, lev):
    half = vh // 2
    c = y0 + half
    for i, l in enumerate(lev):
        x = 2 + i * 3
        n = int(l * half)
        for r in range(n):
            a = colr(r / max(half, 1)) | curses.A_BOLD
            put(win, c - 1 - r, x, "██", a)
            put(win, c + r, x, "██", a)
    put(win, c, 0, "─" * (w - 1), curses.color_pair(11))


def draw_wave(win, y0, vh, w, buf):
    cols = max(w - 4, 10)
    ys = np.interp(np.linspace(0, FFT_N - 1, cols), np.arange(FFT_N), buf)
    half = vh // 2
    c = y0 + half
    prev = c
    for x, s in enumerate(ys):
        y = int(c - np.clip(s * 2.5, -1, 1) * (half - 1))
        lo, hi = min(prev, y), max(prev, y)
        for yy in range(lo, hi + 1):
            put(win, yy, 2 + x, "█", colr(abs(yy - c) / max(half, 1)) | curses.A_BOLD)
        prev = y
    put(win, c, 0, "┄" * (w - 1), curses.color_pair(11))


# ------------------------------------------------------- pantalla de config
def complete_dir(text):
    """Autocompleta una ruta de directorio. Devuelve (nuevo_texto, coincidencias)."""
    if text == "~":
        return "~/", []
    head, tail = os.path.split(text)
    real = os.path.expanduser(head) if head else "."
    try:
        names = [n for n in sorted(os.listdir(real))
                 if os.path.isdir(os.path.join(real, n))
                 and n.lower().startswith(tail.lower())
                 and (tail.startswith(".") or not n.startswith("."))]
    except OSError:
        return text, []
    if not names:
        return text, []
    if len(names) == 1:
        return os.path.join(head, names[0]) + os.sep, names
    pre = os.path.commonprefix(names)
    return (os.path.join(head, pre) if len(pre) > len(tail) else text), names


def settings_screen(stdscr, cfg, pl):
    curses.curs_set(1)
    stdscr.timeout(-1)
    accent = curses.color_pair(10) | curses.A_BOLD
    cyan = curses.color_pair(5) | curses.A_BOLD
    dim = curses.color_pair(11)
    text = cfg["music_dir"]
    cur = len(text)
    msg, ok = "", True

    while True:
        h, w = stdscr.getmaxyx()
        bw = min(max(w - 6, 30), 76)
        bh = 11
        y0, x0 = max((h - bh) // 2, 0), max((w - bw) // 2, 0)
        iw = bw - 6
        off = max(0, cur - iw + 1)

        stdscr.erase()
        put(stdscr, y0, x0, "┌" + "─" * (bw - 2) + "┐", accent)
        for r in range(1, bh - 1):
            put(stdscr, y0 + r, x0, "│", accent)
            put(stdscr, y0 + r, x0 + bw - 1, "│", accent)
        put(stdscr, y0 + bh - 1, x0, "└" + "─" * (bw - 2) + "┘", accent)

        put(stdscr, y0 + 1, x0 + 2, "◢◤ CONFIGURACIÓN ◥◣", accent)
        put(stdscr, y0 + 3, x0 + 2, "Directorio de música:", dim)
        put(stdscr, y0 + 4, x0 + 2, "> ", accent)
        put(stdscr, y0 + 4, x0 + 4, text[off:off + iw], cyan)
        put(stdscr, y0 + 6, x0 + 2, msg[:bw - 4], cyan if ok else accent)
        put(stdscr, y0 + 7, x0 + 2, ("Actual: " + cfg["music_dir"])[:bw - 4], dim)
        put(stdscr, y0 + 9, x0 + 2, "Enter aplicar · Tab completar · Esc cancelar"[:bw - 4], dim)
        try:
            stdscr.move(y0 + 4, x0 + 4 + cur - off)
        except curses.error:
            pass
        stdscr.refresh()

        try:
            k = stdscr.get_wch()
        except curses.error:
            continue

        if k == "\x1b":
            break
        elif k in ("\n", "\r", curses.KEY_ENTER):
            path = os.path.expanduser(text.strip().strip("'\""))
            if not os.path.isdir(path):
                msg, ok = "✗ Ese directorio no existe.", False
                continue
            tracks = collect([path])
            if not tracks:
                msg, ok = "✗ No encontré audio (mp3, flac, wav, ogg, opus, m4a...).", False
                continue
            cfg["music_dir"] = text.strip().strip("'\"")
            saved = save_cfg(cfg)
            pl.selected_folders = []
            pl.selected_files = {}
            pl.load(tracks)
            break
        elif k in (curses.KEY_BACKSPACE, "\x7f", "\b"):
            if cur > 0:
                text, cur = text[:cur - 1] + text[cur:], cur - 1
        elif k == curses.KEY_DC:
            text = text[:cur] + text[cur + 1:]
        elif k == curses.KEY_LEFT:
            cur = max(0, cur - 1)
        elif k == curses.KEY_RIGHT:
            cur = min(len(text), cur + 1)
        elif k in (curses.KEY_HOME, "\x01"):
            cur = 0
        elif k in (curses.KEY_END, "\x05"):
            cur = len(text)
        elif k == "\x15":                       # Ctrl+U: borrar hasta el cursor
            text, cur = text[cur:], 0
        elif k == "\t":
            new, names = complete_dir(text[:cur])
            text, cur = new + text[cur:], len(new)
            msg, ok = ("  ".join(names[:8]) if len(names) > 1 else ""), True
        elif isinstance(k, str) and k.isprintable():
            text, cur = text[:cur] + k + text[cur:], cur + 1
            msg = ""

    curses.curs_set(0)
    stdscr.timeout(33)


# ---------------------------------------------------------- pantalla de búsqueda
def search_screen(stdscr, pl):
    curses.curs_set(1)
    stdscr.timeout(-1)
    accent = curses.color_pair(10) | curses.A_BOLD
    cyan = curses.color_pair(5) | curses.A_BOLD
    dim = curses.color_pair(11)
    query, cur, selected, result_offset = "", 0, 0, 0

    try:
        while True:
            h, w = stdscr.getmaxyx()
            if h < 10 or w < 40:
                stdscr.erase()
                put(stdscr, 0, 0, "Terminal muy pequeña para buscar canciones", accent)
                stdscr.refresh()
                stdscr.get_wch()
                break

            results = match_tracks(pl.tracks, query)
            selected = min(selected, max(len(results) - 1, 0))
            bw = min(max(w - 6, 40), 86)
            bh = min(20, h - 2)
            y0, x0 = max((h - bh) // 2, 0), max((w - bw) // 2, 0)
            iw = bw - 14
            query_offset = max(0, cur - iw + 1)
            rows = max(1, bh - 9)
            if selected < result_offset:
                result_offset = selected
            elif selected >= result_offset + rows:
                result_offset = selected - rows + 1

            stdscr.erase()
            put(stdscr, y0, x0, "┌" + "─" * (bw - 2) + "┐", accent)
            for row in range(1, bh - 1):
                put(stdscr, y0 + row, x0, "│", accent)
                put(stdscr, y0 + row, x0 + bw - 1, "│", accent)
            put(stdscr, y0 + bh - 1, x0, "└" + "─" * (bw - 2) + "┘", accent)
            put(stdscr, y0 + 1, x0 + 2, "◢◤ CANCIONES ◥◣", accent)
            put(stdscr, y0 + 3, x0 + 2, "Buscar: ", accent)
            put(stdscr, y0 + 3, x0 + 10, query[query_offset:query_offset + iw], cyan)

            if results:
                for row, (track_index, path) in enumerate(results[result_offset:result_offset + rows]):
                    index = result_offset + row
                    title = os.path.splitext(os.path.basename(path))[0]
                    attr = cyan if index == selected else dim
                    marker = "[▶]" if index == selected else "[ ]"
                    pointer = "›" if index == selected else " "
                    put(stdscr, y0 + 5 + row, x0 + 2,
                        f"{pointer} {marker} {track_index + 1:02d}  {title}"[:bw - 4], attr)
                put(stdscr, y0 + bh - 4, x0 + 2,
                    f"{selected + 1} de {len(results)} resultados"[:bw - 4], dim)
                put(stdscr, y0 + bh - 2, x0 + 2,
                    "Enter reproducir · ↑/↓ mover · Esc volver"[:bw - 4], dim)
            else:
                message = "Sin pistas para buscar" if not pl.tracks else "Sin coincidencias"
                put(stdscr, y0 + 5, x0 + 2, message, dim)
                put(stdscr, y0 + bh - 2, x0 + 2, "Esc volver"[:bw - 4], dim)

            try:
                stdscr.move(y0 + 3, x0 + 10 + cur - query_offset)
            except curses.error:
                pass
            stdscr.refresh()

            try:
                key = stdscr.get_wch()
            except curses.error:
                continue

            if key == "\x1b":
                break
            if key in ("\n", "\r", curses.KEY_ENTER):
                if results:
                    pl.idx = results[selected][0]
                    pl.start = 0.0
                    pl.paused = False
                    pl.restart = True
                break
            if key in (curses.KEY_UP, "\x10"):
                selected = max(0, selected - 1)
            elif key in (curses.KEY_DOWN, "\x0e"):
                selected = min(max(len(results) - 1, 0), selected + 1)
            elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                if cur > 0:
                    query, cur = query[:cur - 1] + query[cur:], cur - 1
                    selected, result_offset = 0, 0
            elif key == curses.KEY_DC:
                query = query[:cur] + query[cur + 1:]
                selected, result_offset = 0, 0
            elif key == curses.KEY_LEFT:
                cur = max(0, cur - 1)
            elif key == curses.KEY_RIGHT:
                cur = min(len(query), cur + 1)
            elif key in (curses.KEY_HOME, "\x01"):
                cur = 0
            elif key in (curses.KEY_END, "\x05"):
                cur = len(query)
            elif key == "\x15":
                query, cur, selected, result_offset = query[cur:], 0, 0, 0
            elif isinstance(key, str) and key.isprintable():
                query, cur = query[:cur] + key + query[cur:], cur + 1
                selected, result_offset = 0, 0
    finally:
        curses.curs_set(0)
        stdscr.timeout(33)


# ------------------------------------------------------ selector de carpetas
def folders_screen(stdscr, cfg, pl):
    curses.curs_set(0)
    stdscr.timeout(-1)
    accent = curses.color_pair(10) | curses.A_BOLD
    cyan = curses.color_pair(5) | curses.A_BOLD
    dim = curses.color_pair(11)
    folders = list_music_folders(cfg["music_dir"])
    loose_root = os.path.expanduser(cfg["music_dir"])
    loose = list_loose_tracks(loose_root)
    selected = {index for index, folder in enumerate(folders)
                if folder in pl.selected_folders}
    cursor, offset, msg = 0, 0, ""
    expanded = set()

    def marked_loose():
        return [path for path in loose
                if path in pl.selected_files.get(loose_root, set())]

    def set_loose(marked):
        pl.selected_files[loose_root] = set(loose) if marked else set()

    def set_group(index, marked):
        set_folder_state(folders[index], marked, pl.selected_files)

    try:
        while True:
            h, w = stdscr.getmaxyx()
            if h < 10 or w < 40:
                stdscr.erase()
                put(stdscr, 0, 0, "Terminal muy pequeña para elegir carpetas", accent)
                stdscr.refresh()
                stdscr.get_wch()
                break

            visible = flatten_folder_rows(
                folders, expanded, pl.selected_files, loose_root, loose)
            cursor = min(cursor, max(len(visible) - 1, 0))
            bw = min(max(w - 6, 40), 86)
            bh = min(20, h - 2)
            y0, x0 = max((h - bh) // 2, 0), max((w - bw) // 2, 0)
            rows = max(1, bh - 9)
            if cursor < offset:
                offset = cursor
            elif cursor >= offset + rows:
                offset = cursor - rows + 1

            stdscr.erase()
            put(stdscr, y0, x0, "┌" + "─" * (bw - 2) + "┐", accent)
            for row in range(1, bh - 1):
                put(stdscr, y0 + row, x0, "│", accent)
                put(stdscr, y0 + row, x0 + bw - 1, "│", accent)
            put(stdscr, y0 + bh - 1, x0, "└" + "─" * (bw - 2) + "┘", accent)
            put(stdscr, y0 + 1, x0 + 2, "◢◤ CARPETAS DE MÚSICA ◥◣", accent)

            if visible:
                for row, item in enumerate(visible[offset:offset + rows]):
                    index = offset + row
                    kind, group_index, path, name, state = item
                    pointer = "›" if index == cursor else " "
                    if kind == "folder":
                        marker = "[x]" if group_index in selected else "[ ]"
                        label = f"{pointer} {marker} {name} {'▾' if state else '▸'}"
                        x = x0 + 2
                    elif kind == "file_loose":
                        marker = "[x]" if state else "[ ]"
                        label = f"{pointer} {marker} {name}"
                        x = x0 + 2
                    else:
                        base = loose_root if group_index == -1 else folders[group_index]
                        if kind == "tree_dir":
                            marker, suffix = "   ", "/"
                            depth = os.path.relpath(path, base).count(os.sep) + 1
                        else:
                            marker, suffix = ("[x]" if state else "[ ]"), ""
                            depth = os.path.dirname(path).count(os.sep) - base.count(os.sep)
                        label = f"{pointer} {marker} └─ {name}{suffix}"
                        x = x0 + 4 + max(depth, 0) * 2
                    put(stdscr, y0 + 3 + row, x, label[:max(bw - 4 - (x - x0 - 2), 0)],
                        cyan if index == cursor else dim)
                put(stdscr, y0 + bh - 4, x0 + 2,
                    (f"{len(selected)}/{len(folders)} carpetas"
                     + (f" · {len(marked_loose())}/{len(loose)} sueltas" if loose else ""))[:bw - 4], dim)
                put(stdscr, y0 + bh - 2, x0 + 2,
                    "Espacio marcar · a todas · Enter expandir · r aplicar · Esc volver"[:bw - 4], dim)
            else:
                put(stdscr, y0 + 4, x0 + 2, "No encontré carpetas en el directorio configurado.", dim)
                put(stdscr, y0 + bh - 2, x0 + 2, "Esc cancelar"[:bw - 4], dim)
            put(stdscr, y0 + bh - 3, x0 + 2, msg[:bw - 4], accent)
            stdscr.refresh()

            try:
                key = stdscr.get_wch()
            except curses.error:
                continue

            if key == "\x1b":
                break
            item = visible[cursor] if visible else None
            if key in ("\n", "\r", curses.KEY_ENTER) and item and item[0] == "folder":
                group_index = item[1]
                if group_index in expanded:
                    expanded.remove(group_index)
                else:
                    expanded.add(group_index)
                msg = ""
            elif key in ("r", "R"):
                keys = ([loose_root] if marked_loose() else []) + [
                    folder for index, folder in enumerate(folders) if index in selected]
                tracks = collect_marked_tracks(keys, pl.selected_files)
                if tracks:
                    pl.selected_folders = [folder for index, folder in enumerate(folders)
                                           if index in selected]
                    pl.load(tracks)
                    break
                msg = "Marcá al menos una carpeta o canción suelta."
            elif key in (curses.KEY_UP, "k", "\x10"):
                cursor = max(0, cursor - 1)
            elif key in (curses.KEY_DOWN, "j", "\x0e"):
                cursor = min(max(len(visible) - 1, 0), cursor + 1)
            elif key == " " and item:
                kind, group_index, path, _, _ = item
                if kind == "folder":
                    if group_index in selected:
                        selected.remove(group_index)
                        set_group(group_index, False)
                    else:
                        selected.add(group_index)
                        set_group(group_index, True)
                elif kind == "file_loose":
                    toggle_selected_file(loose_root, path, pl.selected_files)
                elif kind == "tree_file":
                    toggle_selected_file(folders[group_index], path, pl.selected_files)
                    if path in pl.selected_files[folders[group_index]]:
                        selected.add(group_index)
                msg = ""
            elif key in ("a", "A") and visible:
                mark_all = (len(selected) + len(marked_loose())) < (len(folders) + len(loose))
                selected = set(range(len(folders))) if mark_all else set()
                for index in range(len(folders)):
                    set_group(index, mark_all)
                if loose:
                    set_loose(mark_all)
                msg = ""
    finally:
        stdscr.timeout(33)


# -------------------------------------------------------------- bucle principal
def ui(stdscr, pl, cfg):
    curses.curs_set(0)
    stdscr.timeout(33)
    stdscr.keypad(True)
    init_colors()
    viz = Viz()
    mode = 0
    accent = curses.color_pair(10) | curses.A_BOLD
    dim = curses.color_pair(11)

    if not pl.tracks:
        settings_screen(stdscr, cfg, pl)

    while not pl.quit:
        k = stdscr.getch()
        has = bool(pl.tracks)
        if k in (ord("q"), 27):
            pl.quit = True
            break
        elif k == ord("c"):
            settings_screen(stdscr, cfg, pl)
            continue
        elif k == ord("d"):
            folders_screen(stdscr, cfg, pl)
            continue
        elif k == ord("v"):
            mode = (mode + 1) % len(MODES)
        elif k in (ord("/"), ord("f")):
            search_screen(stdscr, pl)
            continue
        elif has:
            if k in (ord(" "), ord("k"), 0):                   # space / k / ctrl+space
                pl.toggle()
            elif k in (ord("n"), 14):                          # n / ctrl+n
                pl.jump(1)
            elif k in (ord("p"), 16):                          # p / ctrl+p
                pl.jump(-1)
            elif k in (curses.KEY_RIGHT, ord("l")):
                pl.seek(5)
            elif k in (curses.KEY_LEFT, ord("h")):
                pl.seek(-5)
            elif k == ord("L"):
                pl.seek(30)
            elif k == ord("H"):
                pl.seek(-30)
            elif k in (curses.KEY_UP, ord("+"), ord("=")):
                pl.vol(0.05)
            elif k in (curses.KEY_DOWN, ord("-")):
                pl.vol(-0.05)
            elif k == ord("m"):
                pl.muted = not pl.muted
            elif k == ord("s"):
                pl.shuffle()
            elif k == ord("r"):
                pl.seek(-pl.pos)

        h, w = stdscr.getmaxyx()
        stdscr.erase()
        if h < 10 or w < 40:
            put(stdscr, 0, 0, "Terminal muy pequeña", accent)
            stdscr.refresh()
            continue

        if has:
            current_path = pl.tracks[pl.idx % len(pl.tracks)]
            name = os.path.splitext(os.path.basename(current_path))[0]
            current_dir = os.path.dirname(current_path)
            counter = f"[{pl.idx % len(pl.tracks) + 1:02d}/{len(pl.tracks):02d}] "
        else:
            name = "sin pistas · presiona 'c' para elegir directorio"
            current_dir = cfg["music_dir"]
            counter = "[00/00] "
        state = "❚❚ PAUSA" if pl.paused else "▶ REPRODUCIENDO"
        put(stdscr, 0, 2, "◢◤ TERMINAL-MULTIMEDIA ◥◣  AUDIO", accent)
        put(stdscr, 0, max(w - len(state) - 3, 36), state, accent)
        put(stdscr, 1, 0, "─" * (w - 1), dim)
        put(stdscr, 1, 2, (" DIR: " + current_dir + " ")[:max(w - 6, 0)], dim)
        put(stdscr, 2, 2, counter, dim)
        put(stdscr, 2, 2 + len(counter), name, curses.color_pair(5) | curses.A_BOLD)

        dur = pl.duration or 1
        current_time, total_time = fmt(pl.pos), fmt(pl.duration)
        progress_x = 2 + len(current_time) + 2
        bw = max(w - progress_x - len(total_time) - 2, 10)
        filled = int(bw * min(pl.pos / dur, 1))
        put(stdscr, 3, 2, current_time, accent)
        put(stdscr, 3, progress_x, "━" * filled, curses.color_pair(5))
        put(stdscr, 3, progress_x + filled, "─" * (bw - filled), dim)
        put(stdscr, 3, progress_x + bw + 1, total_time, accent)

        vol = 0 if pl.muted else pl.volume
        vb = int(vol * 10)
        put(stdscr, 4, 2, "VOL ", dim)
        put(stdscr, 4, 6, "▮" * vb + "▯" * (10 - vb), curses.color_pair(4))
        put(stdscr, 4, 17, "MUTE" if pl.muted else f"{int(vol * 100)}%", accent)
        put(stdscr, 4, max(w - 14, 25), f"VIS:{MODES[mode]}", dim)

        y0, vh = 6, h - 9
        nb = max(4, (w - 3) // 3)
        lev = viz.update(pl.buf, nb)
        if mode == 0:
            draw_bars(stdscr, y0, vh, w, lev)
        elif mode == 1:
            draw_mirror(stdscr, y0, vh, w, lev)
        else:
            draw_wave(stdscr, y0, vh, w, pl.buf)

        put(stdscr, h - 2, 0, "─" * (w - 1), dim)
        put(stdscr, h - 1, 1,
            "SPACE pausa  n/p pista  / buscar  d carpetas  ←/→ ±5s  ↑/↓ vol  m mute  v visual  s shuffle  c config  q salir",
            dim)
        stdscr.refresh()


def main():
    os.environ.setdefault("ESCDELAY", "25")
    cfg = load_cfg()
    if sys.argv[1:]:
        tracks = collect(sys.argv[1:])
    else:
        tracks = collect([cfg["music_dir"]])
    pl = Player(tracks)
    try:
        curses.wrapper(ui, pl, cfg)
    finally:
        pl.quit = True
        time.sleep(0.1)


if __name__ == "__main__":
    main()
