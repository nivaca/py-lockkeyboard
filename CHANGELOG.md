Changes
=======

## Unreleased

- The release script (`tools/release.py`) makes the tag with
  nicolasvaughan@proton.me, the address of the signing key, as the
  tagger's, so that GitHub shows the tag as verified; the commits keep
  their own address.

## 0.2.1 (2026-12-06)

- `--install-helper` writes the menu entry also when the RPM is
  installed. Before, it found the package's helper and stopped, with no
  entry. The entry for your account has the package's name, so it takes
  the package entry's place and starts the copy you installed it from;
  `--uninstall-helper` removes it, and the package's comes back.

## 0.2.0 (2026-12-06)

- `--install-helper` also creates a menu entry, "Lock keyboard", for your
  account (`~/.local/share/applications`), with its icon, that starts the
  program from the source folder it was installed from.
  `--uninstall-helper` removes it too. It has the same name as the RPM's
  entry, so the menu never shows two.
- When the helper is installed already and up to date, `--install-helper`
  asks for no password: it only adds the menu entry.
- The window has the program's icon, and the class `py-lockkeyboard`, so
  that the desktop matches it with its menu entry.

## 0.1.0 (2026-12-06)

The first version.

- A window counts down while the keyboard is locked: 30 seconds, or
  `--seconds N`. **+30 s** adds another lap (`--lap N`), and **Unlock
  now**, or closing the window, gives the keyboard back at once.
- The keyboards are taken with the kernel's `EVIOCGRAB`, so the lock works
  on Wayland and on X11. The extra keys of the same keyboard (multimedia,
  power) are locked too.
- Mice, touchpads, trackpoints, tablets and touch screens are never
  locked. `--list` shows what would be locked and what is left free.
- A small helper does the locking as root. The RPM installs it with a
  polkit rule, so that locking asks for no password in the active session;
  from the source, `--install-helper` installs the same once.
- The keyboard can't stay locked by mistake: the helper lets go when the
  window closes or dies, ten seconds after the time runs out even if the
  window hangs, and after two hours at most.
- English and Spanish interface.
- Packages: RPM (also on Copr, `nivaca/py-lockkeyboard`), source and
  wheel, each signed, with `SHA256SUMS` and the public key.
