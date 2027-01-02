py-lockkeyboard
===============

Una ventana pequeña que bloquea el teclado un rato, para poder limpiarlo.
Mientras corre el tiempo, ninguna tecla llega al escritorio ni a ningún
programa; el ratón sigue andando.

La ventana muestra una cuenta regresiva grande (30 segundos, si no se
elige otra cosa) y dos botones:

- **+30 s** suma otra vuelta de tiempo;
- **Desbloquear ya** devuelve el teclado enseguida. Cerrar la ventana hace
  lo mismo.

Cuando la cuenta llega a cero, el teclado se desbloquea y la ventana se
cierra sola.

Cómo funciona
-------------

El programa busca los teclados en `/proc/bus/input/devices` y los toma con
`EVIOCGRAB`, del núcleo, que funciona igual en Wayland y en X11. Solo toma
teclados de verdad (con letras y repetición de teclas), y con ellos las
interfaces de teclas extra del mismo aparato, como las multimedia o la de
apagado. Los ratones, touchpads, trackpoints, tabletas y pantallas táctiles
nunca se bloquean: no se toma nada que tenga ejes de movimiento, botones de
ratón o de toque, o un manejador de ratón, ni siquiera la interfaz de un
receptor inalámbrico que lleva la rueda del ratón. Por eso un teclado con
touchpad en el mismo dispositivo queda sin bloquear.
`py-lockkeyboard --list` muestra qué se bloquearía y qué queda libre.

Tomar un dispositivo de entrada pide acceso a `/dev/input`, que solo tiene
root. Solo el pequeño ayudante (`grabber.py`) corre con esos permisos, y no
usa más que la biblioteca estándar. El RPM lo instala con una regla de
polkit, de modo que bloquear no pide contraseña. Desde el código fuente,
para bloquear sin dar la contraseña cada vez, se instala el ayudante una
sola vez:

    uv run py-lockkeyboard --install-helper

Esto pide la contraseña de administrador por última vez e instala dos
archivos: el ayudante, de root, como
`/usr/local/libexec/py-lockkeyboard-grab`, y una regla de polkit
(`/usr/share/polkit-1/actions/io.github.nivaca.lockkeyboard.policy`) que
deja a la sesión local activa correr ese archivo, y nada más, sin
contraseña. Añade además una entrada en el menú, “Bloquear el teclado”, para
la cuenta
(`~/.local/share/applications/io.github.nivaca.lockkeyboard.desktop`, con su
ícono), que arranca el programa desde esta carpeta del código fuente; si el
ayudante ya está al día, o está el del RPM, solo se añade la entrada, sin
contraseña. Con el RPM instalado, esta entrada ocupa en el menú el lugar de
la del paquete. `--uninstall-helper` lo quita todo, y vuelve la entrada del
paquete. Después de poner al día el programa hay que correr
`--install-helper` otra vez (el programa lo avisa cuando el ayudante
instalado es de otra versión). Sin el ayudante instalado, cada bloqueo pide
la contraseña por `pkexec`. Las cuentas del grupo `input` bloquean
directamente, sin lo uno ni lo otro.

El teclado no puede quedarse bloqueado por error: el ayudante lo suelta
apenas la ventana se cierra o muere, y también al vencerse su propio plazo
(el tiempo del reloj más diez segundos), aunque la ventana se cuelgue.
Como el ayudante instalado no pide contraseña, nunca tiene el teclado más
de dos horas, se le pida lo que se le pida.

Requisitos
----------

- Linux;
- Python 3.14 o posterior, con Tkinter (`python3-tkinter` en Fedora); desde
  el código fuente, uv usa el Python del sistema, porque el Tk del Python
  que baja uv no tiene fuentes escalables, y su texto sale diminuto en una
  pantalla de alta resolución;
- `pkexec`, de polkit, salvo que la cuenta esté en el grupo `input`.

Instalación
-----------

En Fedora, desde Copr:

    sudo dnf copr enable nivaca/py-lockkeyboard
    sudo dnf install py-lockkeyboard

Aparece en el menú como “Bloquear el teclado” y se corre como
`py-lockkeyboard`. Cada versión publicada en GitHub
(https://github.com/nivaca/py-lockkeyboard/releases) trae además el RPM, el
código fuente y una rueda (wheel), cada uno con su firma (`.asc`), el
archivo `SHA256SUMS` con su propia firma y la clave pública que los firmó
todos, `RPM-GPG-KEY-py-lockkeyboard` (huella
`8187 0643 CA22 1AF9 0C30 554E BE68 32CD 3599 4948`). Para comprobarlos:

    gpg --import RPM-GPG-KEY-py-lockkeyboard
    gpg --verify SHA256SUMS.asc SHA256SUMS
    sha256sum --check --ignore-missing SHA256SUMS

y, para el RPM, `sudo rpm --import RPM-GPG-KEY-py-lockkeyboard` y luego
`rpm -K py-lockkeyboard-*.rpm`.

Desde la 0.2.3, cada versión se guarda también en Zenodo, con el código
fuente y sus firmas:
[10.5281/zenodo.25704460](https://doi.org/10.5281/zenodo.25704460) (este DOI
lleva siempre a la versión más reciente).

Cómo correrlo
-------------

Desde el código fuente, con [uv](https://docs.astral.sh/uv/):

    uv run py-lockkeyboard
    uv run py-lockkeyboard --seconds 60 --lap 15

Opciones:

- `-s`, `--seconds N`: cuánto tiempo queda bloqueado el teclado (30 por
  omisión, de 1 a 3600);
- `-l`, `--lap N`: los segundos que suma el botón + (por omisión, los
  mismos de `--seconds`);
- `--list`: muestra los teclados que se bloquearían y los punteros que
  quedan libres, y sale;
- `--install-helper`, `--uninstall-helper`: instala o quita el ayudante
  que bloquea sin contraseña, y la entrada del menú.

La interfaz está en inglés y en español, según el idioma del sistema.

Pruebas
-------

    uv run python tools/test.py

`tools/release.py` hace los paquetes firmados de una versión y, con
`--publish`, manda primero el RPM a Copr, luego pone la etiqueta y publica
en GitHub, y por último deposita la versión en Zenodo (`--no-zenodo` lo
deja fuera).

Licencia
--------

py-lockkeyboard es software libre, de Nicolas Vaughan
(nicolasvaughan@proton.me), bajo la Licencia Pública General de GNU,
versión 3 o posterior. Véase `LICENSE`.
