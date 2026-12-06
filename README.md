py-lockkeyboard
===============

A small window that locks the keyboard for a while, so that it can be
cleaned. While the time runs, no key reaches the desktop or any program;
the mouse keeps working.

The window shows a large countdown (30 seconds unless you choose other)
and two buttons:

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

Taking an input device needs access to `/dev/input`, which only root
has. Only the small helper (`grabber.py`) runs with those rights, and it
uses nothing but the standard library. To lock without a password every
time, install the helper once:

    uv run py-lockkeyboard --install-helper

This asks for the administrator password one last time, and installs two
files: the helper, owned by root, as `/usr/local/libexec/py-lockkeyboard-grab`,
and a polkit rule (`/usr/share/polkit-1/actions/io.github.nivaca.lockkeyboard.policy`)
that lets the active local session run that file, and nothing else, with
no password. `--uninstall-helper` removes both. After an update of the
program, run `--install-helper` again (the program says so when the
installed helper is from another version). Without the installed helper,
each lock asks for the password through `pkexec`. Accounts in the `input`
group lock directly, with neither.

The keyboard can never stay locked by mistake: the helper releases it as
soon as the window closes or dies, and also after its own deadline
(the time on the clock plus ten seconds), even if the window hangs. Since
the installed helper needs no password, it never holds the keyboard for
more than two hours, whatever it is asked.

Requirements
------------

- Linux;
- Python 3.14 or later, with Tkinter (`python3-tkinter` on Fedora);
- polkit's `pkexec`, unless your account is in the `input` group.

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
  that locks without a password.

The interface is in English and Spanish, after the language of the
system.

Tests
-----

    uv run python tools/test.py

Licence
-------

py-lockkeyboard is free software, by Nicolas Vaughan
(nicolasvaughan@proton.me), under the GNU General Public License, version
3 or later. See `LICENSE`.
