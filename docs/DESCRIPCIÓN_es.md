# py-lockkeyboard 0.2.4: descripción

## Análisis

py-lockkeyboard es una ventana pequeña que bloquea el teclado un rato, para limpiarlo sin escribir nada por accidente. Lo hizo Nicolas Vaughan en diciembre de 2026, para su propio escritorio: un teclado necesita un trapo de vez en cuando, y apagar el computador para eso es demasiado.

Los requisitos fueron pocos. Una ventana de Tkinter con una cuenta regresiva de 30 segundos (o lo que se elija), durante la cual el teclado no hace nada; un botón para cancelar con el ratón y otro para sumar una vuelta más de 30 segundos. Al terminar la cuenta, el teclado vuelve solo y la ventana se cierra. El ratón tiene que seguir andando en todo momento, porque es la única manera de cancelar. La interfaz está en inglés y en español, según el idioma del sistema.

## Diseño

Son dos procesos. La ventana (`app.py`) muestra el reloj y los botones; el ayudante (`grabber.py`) toma los teclados y los tiene mientras dura la cuenta. Se separaron porque tomar un dispositivo de entrada pide permisos que la ventana no debe tener: solo el ayudante corre como administrador, cuando hace falta, y no usa más que la biblioteca estándar.

Se hablan por una tubería, una línea por mensaje. El ayudante dice qué dispositivos tomó (`device RUTA NOMBRE`), luego `locked N`, y al final `released`; los fallos van como `error TEXTO`. La ventana le manda `deadline SEGUNDOS` cada vez que se suma una vuelta, y `release` al terminar. El fin de la tubería también lo hace soltar todo, y el ayudante tiene un plazo propio (el tiempo del reloj más diez segundos), de modo que ni una ventana colgada puede dejar el teclado bloqueado.

Los demás módulos son pequeños: `countdown.py` lleva la cuenta regresiva, aparte de Tk; `interface.py` traduce los textos de la ventana, `install.py` instala el ayudante en el sistema, y `desktop.py` escribe la entrada del menú para quien corre el programa desde el código fuente.

## Implementación

Está escrito en Python 3.14, con la biblioteca estándar y Tkinter (ttk) para la ventana. Tiene ocho archivos en `src/` (unas 1200 líneas).

### El bloqueo

Tk puede tomar el teclado para su ventana solo en X11; en Wayland (el escritorio del autor es KDE) un programa no puede quitarle el teclado al compositor. Lo que funciona en los dos está en el núcleo: la petición `EVIOCGRAB` sobre `/dev/input/eventN` le da a un solo archivo abierto todos los eventos del dispositivo. Al cerrarse ese archivo, por la razón que sea, el dispositivo queda libre.

Si la cuenta puede leer los dispositivos (está en el grupo `input`), la ventana corre el ayudante directamente; si no, por `pkexec`, que pide la contraseña de administrador. El ayudante corre como archivo suelto (`python3 -I grabber.py`), sin importar nada del paquete. `pkexec` se niega a correr si `$SHELL` no figura en `/etc/shells`, y en Fedora no figura `/usr/bin/fish`; como el ayudante no usa ningún shell, la ventana le pasa a `pkexec` uno de la lista (`/bin/sh`, si está). Si `pkexec` falla igual, la ventana muestra su salida de errores.

### Una contraseña, no una cada vez

`pkexec` pedía la contraseña de administrador en cada bloqueo. Entrar en el grupo `input` la quitaba, pero deja a cualquier programa de la cuenta leer todas las teclas. `--install-helper` pide la contraseña una sola vez e instala el ayudante como archivo de root (`/usr/local/libexec/py-lockkeyboard-grab`, con `/usr/bin/python3 -I` en su primera línea) y una acción de polkit cuya `exec.path` es ese archivo, permitida sin contraseña en la sesión local activa. La regla nombra solo al ayudante: una para `/usr/bin/python3` dejaría correr cualquier guion como root. `--uninstall-helper` lo quita. Sin él, la ventana usa el acceso directo o `pkexec` con contraseña. Como el ayudante instalado corre sin contraseña, nunca tiene el teclado más de dos horas.

### Qué es un teclado

`/proc/bus/input/devices` da los tipos de evento y las teclas de cada dispositivo, en mapas de bits. Tomar todo lo que tiene el manejador kbd era demasiado: entraban los botones de encendido y la interfaz “Consumer Control” del receptor Logitech, que lleva la rueda del ratón. Quedó otra regla: un teclado de verdad tiene repetición de teclas, las teclas Q, A, Z, Intro y Espacio, y ningún eje; del mismo aparato (el mismo `Phys` sin su última parte) se toman también las interfaces con teclas y sin ejes, como las multimedia. `--list` muestra la elección sin bloquear nada.

### Ratones y touchpads, siempre libres

El ratón es la única manera de cancelar, así que ningún puntero se bloquea. Cuenta como puntero todo lo que tenga ejes de movimiento, botones de ratón, de toque o de lápiz, o un manejador `mouse` o `js`, prueba que se repite sobre la lista final, como última barrera. En Bluetooth todos los aparatos tienen como `Phys` la dirección del adaptador; por eso el aparato se reconoce por el puerto junto con su propia dirección (`Uniq`), y un teclado Bluetooth no arrastra las teclas de unos auriculares ni las de un ratón. Un teclado con touchpad en el mismo dispositivo queda sin bloquear.

### La tecla de la contraseña

El Intro que confirma la contraseña puede seguir pulsado al empezar el bloqueo, y una tecla tomada a medio pulsar se queda repitiendo en el escritorio. Por eso el ayudante espera, hasta tres segundos, a que no haya tecla abajo (`EVIOCGKEY`) antes de tomar nada.

### La ventana

Un reloj grande (M:SS), una barra de progreso, una línea de estado y dos botones: “+30 s” (la vuelta, que sigue a `--lap`) y “Desbloquear ya”. Cerrar la ventana es lo mismo que desbloquear. La cuenta empieza cuando el ayudante dice `locked`, no al abrir la ventana, porque la contraseña puede tardar.

## Validación

Hay 93 pruebas en nueve archivos, que `tools/test.py` corre en paralelo, cada archivo en un proceso propio. Revisan la lectura de la lista de dispositivos (con una muestra real del equipo del autor y otra con teclado de portátil, touchpads I2C y PS/2, TrackPoint, teclado con touchpad propio, ratón de juego con interfaz de teclado, tableta de lápiz y aparatos Bluetooth), la elección de teclados y de sus interfaces extra, que ningún puntero se tome nunca, el protocolo del ayudante (soltar, fin de la entrada, plazo vencido y plazo nuevo, líneas malas), que el ayudante arranque como archivo suelto, la cuenta regresiva y sus vueltas, las traducciones y la ventana misma, en una pantalla virtual (Xvfb, en un número al azar y comprobada con una ventana de verdad, porque en Copr dos compilaciones a la vez chocaron en `:0`, y que vive hasta el final del proceso, porque Tk no suelta la pantalla antes y Xlib abortaba al salir) con un ayudante falso: bloquear, sumar una vuelta, desbloquear, el fin del tiempo, una contraseña cancelada y un fallo de `pkexec` con su mensaje; también el `SHELL` que recibe `pkexec`, el tope de dos horas y la instalación: los dos archivos con sus permisos, la regla que nombra solo al ayudante, el ayudante instalado corriendo con el Python del sistema, la desinstalación, la elección del camino y el aviso de versión. Otras revisan la firma de una versión (con una clave desechable), que el spec, el lanzador y las versiones coincidan con el código, que el tarball conserve los nombres que no son ASCII, y la entrada del menú (dónde va, su `Exec` entre comillas, su validez, su borrado, y lo que hacen con ella `--install-helper` y `--uninstall-helper`), y la ventana en una segunda pantalla de 192 dpi, donde debe salir al doble, con la dpi de fontconfig fijada en 96 y sin ella. Las de `tools/zenodo.py` arman el depósito y lo suben a un Zenodo falso. El bloqueo real, que pide la contraseña y un teclado de verdad, queda fuera de las pruebas.

## Plataforma

Funciona en Linux, con Wayland o con X11, porque el bloqueo lo hace el núcleo. Necesita Python 3.14 o posterior con Tkinter (`python3-tkinter` en Fedora) y `pkexec`, de polkit, salvo que la cuenta esté en el grupo `input`. El RPM es para Fedora 45 y posteriores. No necesita internet.

En una pantalla de alta resolución los tamaños en píxeles (mínimo de la ventana, márgenes, ancho del texto, botones) se multiplican por la escala de Tk (`tk scaling`). Las fuentes van en puntos, pero Tk 9 se los pasa a Xft, que los convierte con la dpi de fontconfig; una regla de `fonts.conf` que la fije en 96 dejaba el texto a la mitad a 192 dpi. Así que la ventana le pregunta a fontconfig (con `ctypes`) qué dpi da, y corrige las fuentes de Tk.

## Ambiente

Fue desarrollado en Fedora 45, con KDE Plasma en Wayland, y uv para el entorno de Python. El código está en https://github.com/nivaca/py-lockkeyboard, con las versiones en su página de versiones (RPM, código fuente y rueda, cada uno firmado, con `SHA256SUMS` y la clave pública). En Fedora se instala desde Copr (`sudo dnf copr enable nivaca/py-lockkeyboard` y `sudo dnf install py-lockkeyboard`); el RPM trae el ayudante y su regla de polkit, y una entrada en el menú, “Bloquear el teclado”. Desde el código fuente se corre con `uv run py-lockkeyboard`, con el Python del sistema (el que baja uv trae un Tk sin Xft, de fuentes que no escalan, y el programa avisa si corre con uno así), y `--install-helper` instala el ayudante y una entrada del menú para la cuenta (en `~/.local/share/applications`, con el mismo nombre que la del RPM, para que no aparezcan dos), que arranca el programa con el Python de ese entorno; con el RPM instalado ocupa el lugar de la del paquete, y `--uninstall-helper` la devuelve. `--seconds N` y `--lap N` cambian la duración y la vuelta. No guarda configuración: todo va en la línea de comandos. `tools/release.py` hace las versiones: Copr primero, luego la etiqueta firmada, GitHub y, desde la 0.2.3, Zenodo (`tools/zenodo.py`: el código de la etiqueta, firmado), con el DOI de concepto 10.5281/zenodo.25704460. Es software libre, bajo la Licencia Pública General de GNU, versión 3 o posterior.
