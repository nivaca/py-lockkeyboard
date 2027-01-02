How py-lockkeyboard was made
============================

py-lockkeyboard is a small window that locks the keyboard for a while, so
that it can be cleaned without typing anything by accident. Nicolas Vaughan
made it in December 2026, for his own desk: a keyboard needs a cloth now and
then, and turning the computer off for that is too much. Here I explain how
it was made, in twelve stages.

py-lockkeyboard is free software, under the GNU General Public License,
version 3 or later. It uses only Python's standard library, with Tkinter
(Tcl/Tk, under a BSD-style licence) for the window; the locking is done
by the Linux kernel, and polkit's `pkexec` (LGPL 2 or later) gives the
helper its rights when needed.

Nicolas Vaughan is Associate Professor of Literature at the School of Arts
and Humanities of the Universidad de los Andes, Bogotá, Colombia.

1. How to lock a keyboard
-------------------------

The requirements were short: a Tkinter window with a countdown of 30
seconds (or what one chooses), during which the keyboard does nothing; a
button to cancel with the mouse, and another to add one more lap of 30
seconds.

The first question was how to make the keyboard useless. Tk can grab the
keyboard for its own window, but only under X11, and my desktop is KDE on
Wayland, where an application cannot take the keyboard from the
compositor. `xinput disable` has the same limit. What works on both is
one level lower, in the kernel: the `EVIOCGRAB` request on an input
device (`/dev/input/eventN`) gives one open file all of its events, and
nobody else, the compositor included, sees them. When that file is closed,
for any reason, the device is free again. This was decisive for safety:
a keyboard that stays locked because a program crashed would be a real
problem, and with `EVIOCGRAB` it cannot happen.

The price is that `/dev/input` belongs to root and the `input` group. I
did not want the whole window to run as root, so the grab lives in a
helper of its own, `grabber.py`, which uses only the standard library and
runs as a loose file (`python3 -I grabber.py`). The window starts it
directly when the account can read the devices, and through `pkexec`
otherwise, which asks for the administrator password. They talk through
a pipe, one line at a time: the helper says which devices it took and
`locked N`; the window sends a new deadline when a lap is added, and
`release` at the end. The end of the pipe also releases everything, and
the helper keeps a deadline of its own (the time on the clock plus ten
seconds), so even a hung window cannot keep the keyboard locked.

2. Which devices are keyboards
------------------------------

`/proc/bus/input/devices` lists every input device with its event types
and its keys as bitmaps. A first rule, "every device with the kbd
handler", took too much: the power and sleep buttons, the laptop hotkeys,
and above all the "Consumer Control" interface of my Logitech receiver,
which carries the horizontal wheel of the mouse. Locking that would have
frozen part of the mouse, the one thing that must keep working.

The rule that stayed has two parts. A true keyboard has key repeat, the
keys Q, A, Z, Enter and Space, and no relative or absolute axes. Then,
from the same physical device (the same `Phys` before its last part),
the extra interfaces with keys and no axes are taken too, so that the
multimedia and power keys of the keyboard are locked as well. On my
machine this takes the Dell keyboard with its two extra interfaces, and
the keyboard of the Logitech receiver with its system keys, and leaves
the mouse, the wheel and the ACPI buttons free. `--list` shows the
choice without locking anything.

One more detail came from the password: the Enter that confirms it may
still be down when the grab starts, and a key taken half pressed keeps
repeating on the desktop. So the helper waits, up to three seconds, until
no key is down (`EVIOCGKEY`) before it grabs.

3. The window
-------------

The window is plain Tkinter with ttk: a large clock in M:SS, a progress
bar, a line of status, the names of the locked devices, and two buttons,
"+30 s" (the lap, which follows `--lap`) and "Unlock now". Closing the
window is the same as unlocking. The countdown starts only when the
helper says `locked`, not when the window opens, since the password may
take a while. When the time runs out the keyboard is released, the window
says so and closes itself a moment later. If the password dialog is
dismissed, the window says that the keyboard was not locked. The
countdown is a small class of its own, apart from Tk, so that it can be
tested with a fake clock. The interface is in English and Spanish, after
the language of the system.

4. Mice and touchpads, checked again
------------------------------------

Mice and touchpads must keep working, since the mouse is the only way to
cancel. My desktop has no touchpad, so I went over the rule again against
the devices it does not have, and found two weak points. A device counted
as a pointer only if it had movement axes; now mouse buttons, touch and
pen buttons, or a `mouse` or `js` handler are enough too, and the
pointer test is applied once more to the final list, extras included, as
a last barrier. And on Bluetooth every device has the adapter's address
as its `Phys`, so a Bluetooth keyboard would have taken as its "extra
keys" the play and pause of a headset, or the keys of a Bluetooth mouse.
The device's own address, in `Uniq`, now goes with the port to tell one
device from another.

The price of putting pointers first is one case left out: a keyboard with
a touchpad on the same input device (some small wireless ones) is not
locked at all. `--list` now shows both lists, what would be locked and
the pointers left free.

5. pkexec and the shell
-----------------------

The first real run stopped at once, with a message from `pkexec`: "The
value for the SHELL variable was not found in the /etc/shells file".
`pkexec` refuses to run when `$SHELL` is not listed there, and on Fedora
`/etc/shells` has `/bin/fish` but not `/usr/bin/fish`, the path my
terminal gives. The helper uses no shell at all, so the window now hands
`pkexec` a `SHELL` from that list (`/bin/sh` if it is there) and leaves
the rest of the environment as it is. The same run showed that the window
read exit code 127 as a dismissed password dialog; it now keeps what
`pkexec` writes on its error output and shows it, and says that no
keyboard was found only when the helper did run and found none.

6. One password, not one each time
----------------------------------

With `pkexec` working, the next thing was that it asked for the
administrator password at every lock, which for a thirty-second cleaning is
too much. Joining the `input` group would have removed the password, but it
lets every program of the account read every key typed, at any time. A
polkit rule is narrower. `--install-helper` asks for the password once and
installs the helper as a file of root,
`/usr/local/libexec/py-lockkeyboard-grab` (`grabber.py` with the system's
`/usr/bin/python3 -I` as its first line), and a polkit action whose
`org.freedesktop.policykit.exec.path` is that file, allowed with no password
for the active local session and with the administrator's otherwise. An
action for `/usr/bin/python3` itself would have let any script run as root,
so the rule names the helper alone, and an ordinary account cannot change a
file that root owns. The installation is done by `install.py`, which also
runs through `pkexec` as a loose file, and writes each file whole (a
temporary file and a rename). `--uninstall-helper` removes both.

The window now picks the best way it has: direct access to the devices,
then the installed helper, then `pkexec` with the password. If the
installed helper differs from the `grabber.py` of the running version, it
is still used (the protocol is the same), and the program says that it
should be installed again. Since anything that runs under the account can
now start the helper with no password, the helper keeps the keyboard two
hours at most, whatever deadline it is given.

7. Packages and the first release
---------------------------------

The first release, 0.1.0, follows the pattern of my other programs. The RPM
puts the package in `/usr/share/py-lockkeyboard`, with a small launcher in
`/usr/bin`, a menu entry with its own icon (a keyboard with a padlock), and,
what matters most here, the helper already installed as
`/usr/libexec/py-lockkeyboard-grab` with its polkit rule. That rule has a
file and an action of its own, apart from those of `--install-helper`, so
that the package and a helper installed by hand never overwrite each other;
the window prefers the helper that matches its own version, the package's
first. The rule is written at build time by `install.py` itself, so that the
two cannot drift apart, and a test checks that the spec and the code name
the same paths. The `%check` of the RPM runs the whole suite in parallel,
the window tests included, in a virtual display.

`tools/release.py` does the rest, in a fixed order: the tests with the
system's Python and again in the uv environment; the RPM, signed with the
project's key and checked with only the public key; the source and a
wheel; a detached signature for each, `SHA256SUMS` and its signature,
all checked as a user would check them. Then, with `--publish`, the
source RPM goes to Copr, which builds and tests it for each Fedora; only
if that works is the tag made, signed and verified, and pushed with
`main` to GitHub, where the release gets every file, its signature and
the public key.

The first run of the release stopped in the `%check` of the RPM: a test
found that `docs/DESCRIPCIÓN_es.md` was not in the source tarball. Without
`-z`, `git ls-files` writes such names quoted, with octal escapes, and
the build took them for files that did not exist. With `-z` the names
come as they are.

8. A menu entry when running from the source
--------------------------------------------

The RPM had a menu entry from the start, but running from the source
there was none. In 0.2.0 `--install-helper` also writes one for the
account, in `~/.local/share/applications` (or `$XDG_DATA_HOME`), with the
icon next to it in the hicolor theme. It is the RPM's own entry, now kept
in the package next to the code so that both use one copy, with another
`Exec`: the Python of the environment it was installed from, with `-m
py_lockkeyboard`, and the same path as `TryExec`, so that the entry goes
away from the menu if that environment is deleted. Arguments are quoted
as the desktop entry rules ask, and `%` doubled. The file has the same
name as the RPM's, and an entry in the user's folder hides the system's,
so the menu never shows two. `--uninstall-helper` removes it with the
rest.

Since the helper was already installed on my machine, `--install-helper`
now asks for no password when the helper is up to date, and only adds
the entry. The window also got the icon (Tk 9 reads SVG) and the class
`py-lockkeyboard`, which the entry names in `StartupWMClass`, so that the
desktop puts the window with its entry.

The first Copr build of 0.2.0 failed on Rawhide, and passed on Fedora 45:
the window tests could not connect to the display `:0` that their Xvfb
had just reported, most likely because two builds ran side by side and
took the same number. The tests now start Xvfb on a random display, wait
until Tk can open a window on it, try other numbers if not, and skip the
window tests with a reason if none works.

9. The entry with the package installed
---------------------------------------

`--install-helper` stopped as soon as it found the RPM's helper up to date,
since the package needs no second helper; but it stopped before the menu
entry too, so with the RPM installed it wrote none. That was a choice of
mine, to keep the package's entry in the menu, and it was the wrong one:
whoever runs `--install-helper` from the source wants the entry. In 0.2.1 it
skips only the helper. The entry is written with the package's name, so it
takes the place of the package's in the menu and starts the copy it was
installed from, and the program says so; `--uninstall-helper` removes it,
and the package's entry comes back. Four new tests run `--install-helper`
and `--uninstall-helper` with a fake `pkexec` and a temporary data folder:
with the package's helper, with none, with an installation that fails (no
entry is written then), and the removal.

10. Large screens
-----------------

On my laptop, whose screen has a scale of 2 (192 dpi), the window came
out small, and its text even smaller. There were three causes, one on top
of the other. The sizes in the code (the window's minimum, the margins,
the width at which the text wraps, the padding of the buttons) were
pixels, right for a screen of 96 dpi and half as big on mine; they are
now multiplied by the screen's scale, which Tk knows (`tk scaling`, from
`Xft.dpi` or the screen's size), and never by less than 1.

The fonts should not have needed that, since Tk gives their sizes in
points. But Tk 9 hands those points to Xft, and Xft turns them into
pixels with the dpi of fontconfig, not Tk's; and my `fonts.conf` has a
rule that sets the dpi of every font to 96, as many desktops do (GTK and
Qt, which give fontconfig pixel sizes, never notice it). So Tk measured
everything at 192 dpi and Xft drew the letters at 96. Tk accepts no
fontconfig pattern with a size in pixels, so the window asks fontconfig
itself, through `ctypes`, which dpi it gives a font when it is offered
Tk's, and multiplies the size of Tk's fonts by the difference: by 2
here, by 1 where there is no such rule.

The third cause was the Python. uv had made the environment with the
Python it downloads, whose Tk was built without Xft: it has only the old
bitmap fonts of X, which do not scale at all. The project now tells uv
to prefer the system's Python, and the program warns when its Tk has no
scalable fonts. Five new tests start a second Xvfb, at 192 dpi: the
window must be twice as big as on the first, fonts included, and the
same with and without a `fonts.conf` that sets the dpi to 96, each case
in a process of its own with a home of its own, since fontconfig also
reads the `fonts.conf` of the account that runs the tests.

11. Tests that failed after passing
-----------------------------------

Some weeks after 0.2.2, the release stopped at its first step: every test
of `test_app.py` passed, and then the process ended with "XIO: fatal IO
error" and a failure. A few lines outside the tests showed why. Tk keeps
its connection to the display open until the process ends, even when
every window has been destroyed, and the fixtures stopped their Xvfb at
the end of the module, before that; when the process exited, Xlib found
the server gone and aborted. It had always been so, but only after an
update of the system did the abort turn into a failed exit. Xvfb now
starts with `PR_SET_PDEATHSIG`, so that the kernel stops it when the test
process ends, after Tk has closed its connection, and the fixtures no
longer stop it themselves.

12. Zenodo
----------

py-lockkeyboard was public from the start, but its releases were only on
GitHub, and all my other public projects also keep each version on
Zenodo, with a DOI. So `tools/zenodo.py` and its tests came from py-abbr
as they are, and `.zenodo.json` holds the metadata. The release script
checks for the token before it builds anything, collects the deposit
after the tag and before the push (the source of the tag as a `.zip`,
its signature, `SHA256SUMS` with its own and the public key, all checked
with that key), and uploads it last, after GitHub. 0.2.3 was already
released, so I deposited it by hand from its tag. Zenodo answered twice
with a 504 in the middle of the upload; the draft kept the files that had
arrived, and `upload --resume` finished it. The concept DOI is
[10.5281/zenodo.25704460](https://doi.org/10.5281/zenodo.25704460).

Testing
-------

There are 93 tests, in nine files, run in parallel by `tools/test.py`. They
check the reading of the device list (with a real sample of my machine, and
a second one with a laptop keyboard, an I2C and a PS/2 touchpad, a
TrackPoint, a keyboard with its own touchpad, a gaming mouse with a keyboard
interface, a pen tablet and Bluetooth devices), the choice of keyboards and
of their extra interfaces, that no pointer is ever taken, the protocol of
the helper (release, end of input, deadline and new deadline, bad lines),
that the helper runs as a loose file, the countdown and its laps, the
translations, and the window itself, in a virtual display (Xvfb) with a fake
helper: locking, a lap, unlocking, the time running out, a cancelled
password and a failure of `pkexec` with its message, the `SHELL` given to
`pkexec`, the cap of two hours, and the installation: the helper and the
polkit rule written with their modes, the rule naming only the helper, the
installed helper running with the system's Python, the removal, the choice
among the three ways to lock, and the check of the installed version. Others
check the signing of a release (with a throwaway key, never mine) and that
the spec, the launcher and the versions agree with the code, that the source
tarball keeps names that are not ASCII, and the menu entry: where it goes,
its `Exec` quoted, its validity (`desktop-file-validate`), its removal, and
what `--install-helper` and `--uninstall-helper` do with it. The window is
also drawn on a second display at 192 dpi, where it must be twice as big,
with fontconfig's dpi fixed at 96 and without it. The tests of
`tools/zenodo.py` run its deposit against a fake Zenodo. The real grab,
which needs the password and a real keyboard, is not part of the tests.

The program has 8 Python files in `src/` (about 1,200 lines) and 9 test
files (about 1,650 lines); the tools for testing, building, releasing and
depositing add five more.
