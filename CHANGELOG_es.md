# Registro de cambios

Los cambios notables de py-lockkeyboard. Las versiones están en
[GitHub](https://github.com/nivaca/py-lockkeyboard/releases) y, desde la
0.2.3, en [Zenodo](https://doi.org/10.5281/zenodo.25704460).

## Sin publicar

- Cada versión se deposita también en Zenodo, con un DOI propio: el código
  de la etiqueta como `.zip`, su firma, `SHA256SUMS` con su firma y la
  clave pública. Lo hace `tools/release.py` al final, después de GitHub
  (`--no-zenodo` lo deja fuera, `--zenodo-draft` deja un borrador), con
  `tools/zenodo.py`. La 0.2.3 se depositó a mano, desde su etiqueta.

## 0.2.3 — 2026-12-27

- La versión adjunta la clave pública del proyecto, la de `packaging/`, y ya
  no la exporta del llavero de la máquina que compila: la copia de ahí puede
  llevar otras identidades, y así fue con la primera clave adjunta a 0.2.2
  (se reemplazó el mismo día). La compilación se detiene si la clave lleva
  una dirección que no es mía.
- El guion de publicación (`tools/release.py`) pone la etiqueta con la
  dirección de la clave de firma como la de quien etiqueta, para que GitHub
  la muestre como verificada.
- Las pruebas de la ventana ya no fallan después de pasar. Tk conserva su
  conexión a la pantalla hasta que el proceso termina, aunque se hayan
  destruido todas las ventanas, y las pruebas paraban su Xvfb antes: al
  salir, Xlib abortaba el proceso (“XIO: fatal IO error”) y
  `tools/test.py` contaba `test_app.py` como fallido, lo que detenía la
  publicación. Ahora Xvfb vive hasta que termina el proceso de las
  pruebas, y el núcleo lo para entonces (`PR_SET_PDEATHSIG`).

## 0.2.2 — 2026-12-09

- La ventana sigue la escala de la pantalla: en una pantalla HiDPI (de
  192 dpi, por ejemplo) su tamaño, márgenes, botones y barra de progreso
  crecen con ella, en lugar de quedarse con los píxeles de una pantalla
  corriente.
- El texto ya no sale a la mitad de su tamaño cuando fontconfig fija la
  dpi de todas las fuentes (una regla `dpi` en `fonts.conf`, a menudo de
  96): Tk le da a Xft los tamaños en puntos, y Xft los dibujaba a esa dpi.
  La ventana le pregunta a fontconfig qué dpi da, y corrige las fuentes.
- Desde el código fuente, uv prefiere ahora el Python del sistema
  (`python-preference = "system"`): el Python que baja uv trae un Tk sin
  Xft, cuyas fuentes de mapa de bits quedan diminutas en HiDPI. El
  programa avisa cuando corre con un Tk así.
- El guion de publicación (`tools/release.py`) pone la etiqueta con
  nicolasvaughan@proton.me, la dirección de la clave de firma, como la de
  quien etiqueta, para que GitHub la muestre como verificada; los commits
  conservan la suya.

## 0.2.1 — 2026-12-06

- `--install-helper` escribe la entrada del menú también cuando el RPM
  está instalado. Antes encontraba el ayudante del paquete y se detenía,
  sin entrada. La entrada de la cuenta tiene el nombre de la del paquete,
  así que ocupa su lugar y arranca la copia desde la que se instaló;
  `--uninstall-helper` la quita, y vuelve la del paquete.

## 0.2.0 — 2026-12-06

- `--install-helper` crea además una entrada en el menú, “Bloquear el
  teclado”, para la cuenta (`~/.local/share/applications`), con su ícono,
  que arranca el programa desde la carpeta del código fuente de la que se
  instaló. `--uninstall-helper` también la quita. Tiene el mismo nombre que
  la del RPM, así que el menú nunca muestra dos.
- Si el ayudante ya está instalado y al día, `--install-helper` no pide
  contraseña: solo añade la entrada del menú.
- La ventana tiene el ícono del programa y la clase `py-lockkeyboard`, para
  que el escritorio la junte con su entrada del menú.

## 0.1.0 — 2026-12-06

Primera versión: una ventana que bloquea el teclado por un rato, para
limpiarlo, y deja libres todos los ratones y touchpads.

- Una ventana lleva la cuenta regresiva mientras el teclado está
  bloqueado: 30 segundos, o `--seconds N`. **+30 s** suma otra vuelta
  (`--lap N`), y **Desbloquear ya**, o cerrar la ventana, devuelve el
  teclado enseguida.
- Los teclados se toman con `EVIOCGRAB`, del núcleo, así que el bloqueo
  funciona en Wayland y en X11. Las teclas extra del mismo teclado
  (multimedia, apagado) también se bloquean.
- Ratones, touchpads, trackpoints, tabletas y pantallas táctiles nunca se
  bloquean. `--list` muestra qué se bloquearía y qué queda libre.
- Un pequeño ayudante bloquea como root. El RPM lo instala con una regla
  de polkit, de modo que bloquear no pide contraseña en la sesión activa;
  desde el código fuente, `--install-helper` instala lo mismo una vez.
- El teclado no puede quedarse bloqueado por error: el ayudante lo suelta
  cuando la ventana se cierra o muere, diez segundos después de acabado el
  tiempo aunque la ventana se cuelgue, y a las dos horas como mucho.
- Interfaz en inglés y en español.
- Paquetes: RPM (también en Copr, `nivaca/py-lockkeyboard`), código fuente
  y rueda, cada uno firmado, con `SHA256SUMS` y la clave pública.
