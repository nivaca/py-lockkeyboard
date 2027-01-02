# Changelog

All notable changes to py-lockkeyboard. The releases are on
[GitHub](https://github.com/nivaca/py-lockkeyboard/releases) and, since
0.2.3, on [Zenodo](https://doi.org/10.5281/zenodo.25704460).

## Unreleased

## 0.2.4 — 2027-01-01

- The documentation was revised, in English and in Spanish: plainer wording,
  and no contractions, also in the help of the release tool.
- `pyproject.toml` takes uv_build 0.14 too (`<0.15`, was `<0.14`): Fedora
  Rawhide has uv-build 0.14.0, and an RPM build there found nothing to
  build with; 0.14.0 makes the same wheel and source package as 0.13.

## 0.2.3 — 2026-12-27

- The release attaches the project's public key, the one in `packaging/`,
  and no longer exports it from the keyring of the machine that builds: a
  copy there may carry other identities, and so did the first key attached
  to 0.2.2 (it was replaced the same day). The build stops if the key
  carries an address that is not mine.
- The release script (`tools/release.py`) makes the tag with the address of
  the signing key as the tagger's, so that GitHub shows the tag as verified.
- The window tests no longer fail after passing. Tk keeps its connection
  to the display until the process ends, even with every window
  destroyed, and the tests stopped their Xvfb before that: on exit Xlib
  aborted the process ("XIO: fatal IO error"), and `tools/test.py` counted
  `test_app.py` as failed, which stopped the release. Xvfb now lives until
  the test process ends, and the kernel stops it then
  (`PR_SET_PDEATHSIG`).

## 0.2.2 — 2026-12-09

- The window follows the screen's scale: on a HiDPI screen (192 dpi,
  say) its size, margins, buttons and progress bar grow with it, instead
  of keeping the pixels of an ordinary screen.
- The text no longer comes out at half size when fontconfig sets the dpi
  of every font (a `dpi` rule in `fonts.conf`, often 96): Tk gives Xft its
  sizes in points, and Xft drew them at that dpi. The window asks
  fontconfig which dpi it gives, and makes the fonts up for it.
- Running from the source, uv now prefers the system's Python
  (`python-preference = "system"`): the Python that uv downloads has a
  Tk without Xft, whose bitmap fonts stay tiny on a HiDPI screen. The
  program warns when it runs on such a Tk.
- The release script (`tools/release.py`) makes the tag with
  nicolasvaughan@proton.me, the address of the signing key, as the
  tagger's, so that GitHub shows the tag as verified; the commits keep
  their own address.

## 0.2.1 — 2026-12-06

- `--install-helper` writes the menu entry also when the RPM is
  installed. Before, it found the package's helper and stopped, with no
  entry. The entry for your account has the package's name, so it takes
  the package entry's place and starts the copy you installed it from;
  `--uninstall-helper` removes it, and the package's comes back.

## 0.2.0 — 2026-12-06

- `--install-helper` also creates a menu entry, "Lock keyboard", for your
  account (`~/.local/share/applications`), with its icon, that starts the
  program from the source folder it was installed from.
  `--uninstall-helper` removes it too. It has the same name as the RPM's
  entry, so the menu never shows two.
- When the helper is installed already and up to date, `--install-helper`
  asks for no password: it only adds the menu entry.
- The window has the program's icon, and the class `py-lockkeyboard`, so
  that the desktop matches it with its menu entry.

## 0.1.0 — 2026-12-06

First version: a window that locks the keyboard for a while, for cleaning
it, and leaves every mouse and touchpad free.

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
