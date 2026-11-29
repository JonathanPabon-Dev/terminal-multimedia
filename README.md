# terminal-multimedia

Reproductor de música para terminal con visualizador de audio y selector de biblioteca.

Un solo archivo (`terminal-multimedia.py`) con reproducción vía `ffmpeg`, salida de audio
con `sounddevice`, interfaz en `curses` y visualizaciones calculadas con `numpy`.

## Requisitos

- Python 3.10 o superior
- `ffmpeg` y `ffprobe` en el `PATH`
- `numpy` y `sounddevice` (`python -m pip install numpy sounddevice`)

Formatos reconocidos: `mp3`, `flac`, `wav`, `ogg`, `opus`, `m4a`, `aac`, `wma`.

## Uso

```bash
python terminal-multimedia.py                 # usa el directorio configurado
python terminal-multimedia.py ~/Musica        # carpetas o archivos, solo esta sesión
```

La primera vez que no hay pistas abre la configuración para elegir el directorio base.
La configuración se guarda en `~/.config/terminal-multimedia/config.json`
(respetando `XDG_CONFIG_HOME`).

## Teclas del reproductor

| Tecla | Acción |
| --- | --- |
| `Espacio` / `k` | Pausa / reanudar |
| `n` / `p` | Pista siguiente / anterior |
| `←` / `→` o `h` / `l` | Retroceder / avanzar 5 s |
| `H` / `L` | Retroceder / avanzar 30 s |
| `↑` / `↓` o `+` / `-` | Volumen |
| `m` | Silenciar |
| `v` | Cambiar visualización (BARS, MIRROR, WAVE) |
| `s` | Mezclar la lista una vez, manteniendo la pista actual |
| `/` o `f` | Buscador de canciones |
| `d` | Selector de carpetas y canciones |
| `c` | Configuración del directorio |
| `q` / `Esc` | Salir |

El temporizador se muestra como `hh:mm:ss` y la cabecera `DIR:` indica la carpeta de la
canción que está sonando.

## Buscador de canciones

Abre con `/` o `f`. Filtra por título sin distinguir mayúsculas, navega con `↑` / `↓`
y reproduce la coincidencia elegida con `Enter` sin alterar el orden de la lista.
`Esc` vuelve sin cambios.

## Selector de carpetas y canciones

Abre con `d` sobre el directorio musical configurado:

- Las **carpetas** son las únicas filas con flecha: `Enter` las despliega o contrae en el
  mismo panel y sus canciones aparecen anidadas debajo.
- Las **canciones sueltas** de la raíz aparecen como filas simples al inicio, sin grupo.
- `Espacio` marca o desmarca la fila enfocada: una carpeta aplica el estado a todas sus
  canciones, así que una carpeta desmarcada nunca conserva canciones marcadas; marcar una
  canción marca también su carpeta.
- `a` marca o desmarca todas las carpetas y canciones sueltas.
- `r` aplica la selección y reproduce solo las canciones marcadas.
- `Esc` vuelve al reproductor conservando la selección de la sesión.
- El contador inferior muestra `carpetas` y `sueltas` marcadas.

## Arquitectura

| Componente | Responsabilidad |
| --- | --- |
| `collect`, `list_music_folders`, `list_loose_tracks` | Descubrimiento de audio |
| `match_tracks` | Búsqueda por título |
| `build_folder_tree`, `flatten_folder_rows` | Filas del selector con carpetas expandidas |
| `set_folder_state`, `toggle_selected_file`, `collect_marked_tracks` | Estado de selección y lista final |
| `Player` | Hilo de audio, decodificación con `ffmpeg`, controles |
| `Viz` | FFT y niveles para las visualizaciones |
| `settings_screen`, `search_screen`, `folders_screen`, `ui` | Pantallas y bucle principal |

El estado de selección vive en `Player.selected_files` (mapa carpeta → conjunto de rutas) y
`Player.selected_folders`; la reproducción siempre pasa por `collect_marked_tracks`.

## Pruebas

```bash
python -m unittest -v test_terminal_multimedia.py
```

Los tests cubren los helpers puros: búsqueda, formato de tiempo, descubrimiento de carpetas
y canciones sueltas, árbol, propagación de estado de carpeta, selección individual y lista
final. No hay automatización de `curses`: la interacción se verifica manualmente.

## Historial de desarrollo

1. Reproductor base con visualizador y configuración.
2. Buscador de canciones (`/`) con navegación y salto a la pista.
3. Selector de carpetas con selección persistente y atajo `a` para todas.
4. `DIR:` con la carpeta de la pista actual y temporizador `hh:mm:ss`.
5. Árbol de canciones dentro del selector, expandiendo la carpeta en el mismo panel.
6. Propagación del estado de carpeta a sus canciones y canciones sueltas de la raíz.
7. Canciones sueltas como filas simples, sin grupo.

## Licencia

MIT — ver `LICENSE`.

El detalle de requerimientos, tareas y decisiones vive en
`odd/tasks/folder-file-selection.md`.
