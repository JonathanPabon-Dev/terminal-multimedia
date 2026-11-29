# Folder and file selection

Feature: persistent folder selection with per-file tree controls.
Status: active; implementation is tracked in two tasks.

## Specs

S1. "no se ven los ss del temporizador inicial."
S2. "en el selector de carpetas vamos a incluir visualizacion arbol para marcar/desmarcar los archivos tambien."
S3. "para ello asigna una opcion que ingrese a controlar la carpeta."
S4. "finalmente se reproduciran los archivos marcados de las carpetas marcadas."
S5. When a folder is marked, all of its files start marked; the user confirmed this choice.
S6. "quiero que la visualizacion de seleccion de carpetas y de canciones sea igual."
S7. "el arbol de canciones para seleccionar no tiene el mismo diseño del marco que tiene el selector de carpetas e incluso el buscador de canciones que respeta un borde de color y un título"
S8. "has que el arbol de canciones se despligue desde la carpeta en la misma modal de arbol de carpetas, el boton envés de abrir el arbol de canciones por separado, despliega la lista ahí mismo bajo la carpeta."
S9. "cuando marque o desmarque todos, debe aplicar a sus hijos(canciones), es decir, no puede quedar la carpeta desmarcada pero sus canciones marcadas."
S10. "adicionalmente, en la carpeta raiz hay canciones sueltas que no estan apareciendo en el selector y deberian aparecer tambien"
S11. "las cnaciones sueltas no las metas en un grupo, dejalas sueltas simplemente. es claro que las carpetas son las que tienen la flecha."
S12. "documenta el desarrollo e inicia un repo en git"

## Tasks

T1 — S1, S4-S5 — inline selection-state and timer layout — done; commit: unavailable because the project baseline is untracked.
T2 — S2-S4, S6-S8 — inline tree selector, folder-picker integration, and matching song-selector presentation — done; commit: unavailable because the project baseline is untracked.

T3 — S9-S10 — inline group propagation and loose root songs — done; commit: unavailable because the project baseline is untracked.
T4 — S11 — loose songs as flat rows without a group — done; commit: unavailable because the project baseline is untracked.
T5 — S12 — development documentation and initial repository — done; commit: 19c59cc.

## Log

L1 — "no se ven los ss del temporizador inicial. en el selector de carpetas vamos a incluir visualizacion arbol para marcar/desmarcar los archivos tambien. para ello asigna una opcion que ingrese a controlar la carpeta. finalmente se reproduciran los archivos marcados de las carpetas marcadas."
L2 — User chose: "Marcar todos sus archivos" when a folder is marked.
L3 — T1 verified: 5 unit tests passed and Python syntax parsed successfully.
L4 — T2 verified: 7 unit tests passed and Python syntax parsed successfully. Native review assessment was unassessable because all project files are untracked.
L5 — "has el diseño de lista de canciones igual al de carpetas."
L6 — "quiero que la visualizacion de seleccion de carpetas y de canciones sea igual."
L7 — S6 verified: 7 unit tests passed and Python syntax parsed successfully. Visual screenshot capture was unavailable because this project has no design sources, canvas, or automated terminal capture harness.
L8 — "el arbol de canciones para seleccionar no tiene el mismo diseño del marco que tiene el selector de carpetas e incluso el buscador de canciones que respeta un borde de color y un título"
L9 — S7 verified: 7 unit tests passed and Python syntax parsed successfully. Visual screenshot capture remains unavailable because this project has no design sources, canvas, or automated terminal capture harness.
L10 — "has que el arbol de canciones se despligue desde la carpeta en la misma modal de arbol de carpetas, el boton envés de abrir el arbol de canciones por separado, despliega la lista ahí mismo bajo la carpeta."
L11 — S8 verified: 9 unit tests passed, Python compiled successfully, and no `tree_screen` reference remains. Native review assessment was unassessable because all project files are untracked.
L12 — "cuando marque o desmarque todos, debe aplicar a sus hijos(canciones), es decir, no puede quedar la carpeta desmarcada pero sus canciones marcadas. adicionalmente, en la carpeta raiz hay canciones sueltas que no estan apareciendo en el selector y deberian aparecer tambien"
L13 — S9-S10 verified: 12 unit tests passed and Python compiled successfully. The obsolete `mark_folder_files` helper and its superseded test were removed. Native review remains unassessable because all project files are untracked.
L14 — "las cnaciones sueltas no las metas en un grupo, dejalas sueltas simplemente. es claro que las carpetas son las que tienen la flecha."
L15 — S11 verified: 12 unit tests passed and Python compiled successfully; no loose-group row remains. Native review remains unassessable because all project files are untracked.
L16 — "documenta el desarrollo e inicia un repo en git"
L17 — S12 verified: `README.md` and `.gitignore` added; 12 unit tests passed; initial commit 19c59cc created on `master` with the player, tests, and documentation; working tree clean. Native review was not run: the candidate is the full initial import and the next inspect transition requires a committed base range that does not exist for a first commit.
