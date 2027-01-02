py-lockkeyboard
===============

A small window that locks the keyboard for a while, so that it can be
cleaned. While the time runs, no key reaches the desktop or any program;
the mouse keeps working.

The window shows a large countdown (30 seconds, unless you choose another
time) and two buttons:

- **+30 s** adds another lap of time;
- **Unlock now** gives the keyboard back at once. Closing the window does
  the same.

When the count reaches zero the keyboard is unlocked and the window
closes by itself.

How it works
------------

The program finds the keyboards in `/proc/bus/input/devices` and takes
them with the kernel's `EVIOCGRAB`, which works the same on Wayland and
on X11. Only true keyboards are taken (they must have letters and key
repeat), together with the extra-key interfaces of the same device, such
as their multimedia or power keys. Mice, touchpads, trackpoints, tablets
and touch screens are never locked: nothing with movement axes, mouse or
touch buttons, or a mouse handler is taken, not even the interface of a
wireless receiver that carries the wheel of the mouse. A keyboard with a
touchpad built into the same device is therefore left unlocked.
`py-lockkeyboard --list` shows what would be locked and what is left
free.

Taking an input device needs access to `/dev/input`, which only root has.
Only the small helper (`grabber.py`) runs with those rights, and it uses
nothing but the standard library. The RPM installs it with a polkit rule, so
that locking needs no password. When you run it from the source, install the
helper once, and locking will not ask for the password each time:

    uv run py-lockkeyboard --install-helper

This asks for the administrator password one last time, and installs two
files: the helper, owned by root, as
`/usr/local/libexec/py-lockkeyboard-grab`, and a polkit rule
(`/usr/share/polkit-1/actions/io.github.nivaca.lockkeyboard.policy`) that
lets the active local session run that file, and nothing else, with no
password. It also adds a menu entry, "Lock keyboard", for your account
(`~/.local/share/applications/io.github.nivaca.lockkeyboard.desktop`, with
its icon), which starts the program from this source folder; if the helper
is already up to date, or the RPM's is installed, only the entry is added,
with no password. With the RPM installed, this entry takes the place of the
package's in the menu. `--uninstall-helper` removes all of them, and the
package's entry comes back. After an update of the program, run
`--install-helper` again (the program says so when the installed helper is
from another version). Without the installed helper, each lock asks for the
password through `pkexec`. Accounts in the `input` group lock directly, with
neither.

The keyboard can never stay locked by mistake: the helper releases it as
soon as the window closes or dies, and also after its own deadline
(the time on the clock plus ten seconds), even if the window hangs. Since
the installed helper needs no password, it never holds the keyboard for
more than two hours, whatever it is asked.

Requirements
------------

- Linux;
- Python 3.14 or later, with Tkinter (`python3-tkinter` on Fedora); from the
  source, uv uses the system's Python, since the Tk of the Python that uv
  downloads has no scalable fonts, and its text is tiny on a high-resolution
  screen;
- polkit's `pkexec`, unless your account is in the `input` group.

Installing
----------

On Fedora, from Copr:

    sudo dnf copr enable nivaca/py-lockkeyboard
    sudo dnf install py-lockkeyboard

It appears in the menu as "Lock keyboard", and runs as `py-lockkeyboard`.
Every release on GitHub (https://github.com/nivaca/py-lockkeyboard/releases)
also has the RPM, the source and a wheel, each with its signature
(`.asc`), the file `SHA256SUMS` with its own signature, and the public key
that signed them all, `RPM-GPG-KEY-py-lockkeyboard` (fingerprint
`8187 0643 CA22 1AF9 0C30 554E BE68 32CD 3599 4948`). To check them:

    gpg --import RPM-GPG-KEY-py-lockkeyboard
    gpg --verify SHA256SUMS.asc SHA256SUMS
    sha256sum --check --ignore-missing SHA256SUMS

and, for the RPM, `sudo rpm --import RPM-GPG-KEY-py-lockkeyboard` and then
`rpm -K py-lockkeyboard-*.rpm`.

Every release since 0.2.3 is also kept on Zenodo, with the source and its
signatures:
[10.5281/zenodo.25704460](https://doi.org/10.5281/zenodo.25704460) (this DOI
always leads to the newest version).

Running it
----------

From the source, with [uv](https://docs.astral.sh/uv/):

    uv run py-lockkeyboard
    uv run py-lockkeyboard --seconds 60 --lap 15

Options:

- `-s`, `--seconds N`: how long the keyboard stays locked (default 30,
  from 1 to 3600);
- `-l`, `--lap N`: seconds that the + button adds (default: the same as
  `--seconds`);
- `--list`: list the keyboards that would be locked and the pointers left
  free, and exit;
- `--install-helper`, `--uninstall-helper`: install or remove the helper
  that locks without a password, and the menu entry.

The interface is in English and Spanish, after the language of the
system.

Tests
-----

    uv run python tools/test.py

`tools/release.py` makes the signed packages of a release, and with
`--publish` sends the RPM to Copr first, then tags and publishes on
GitHub, and last deposits the release on Zenodo (`--no-zenodo` leaves it
out).

Licence
-------

py-lockkeyboard is free software, by Nicolas Vaughan
(nicolasvaughan@proton.me), under the GNU General Public License, version
3 or later. See `LICENSE`.
