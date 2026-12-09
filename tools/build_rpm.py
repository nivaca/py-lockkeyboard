#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Hace el paquete de Fedora (RPM) de py-lockkeyboard, firmado.

    tools/build_rpm.py                         # RPM de código y binario en build/rpm/
    tools/build_rpm.py --srpm                  # solo el de código (el que pide Copr)
    tools/build_rpm.py --mock fedora-45-x86_64 # recompilarlo en un chroot limpio de mock
    tools/build_rpm.py --copr nivaca/py-lockkeyboard  # mandarlo a Copr

La versión sale de __version__ en src/py_lockkeyboard/__init__.py. Las fuentes son los
archivos del árbol de trabajo de git (también los aún no confirmados, pero no los
ignorados), para poder probar un paquete antes de confirmar.

Cada RPM se firma con la clave del proyecto, SIGNING_KEY (o $SIGNING_KEY, en un caso
excepcional), y se comprueba como lo haría dnf: en una base de RPM propia que solo tiene
la clave pública exportada junto a los paquetes (build/rpm/RPM-GPG-KEY-py-lockkeyboard).
Si un paquete no se comprueba, todo se detiene.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

if sys.version_info < (3, 14):
    sys.exit("py-lockkeyboard needs Python 3.14 or later.")

HERE = Path(__file__).resolve().parent.parent
NAME = "py-lockkeyboard"
BUILD = HERE / "build"
# la clave de firma del proyecto (Nicolas Vaughan, RPM signing, ed25519, 2026), la misma en
# todas las máquinas del autor; su parte pública está en packaging/RPM-GPG-KEY-py-lockkeyboard
SIGNING_KEY = os.environ.get("SIGNING_KEY") or "81870643CA221AF90C30554EBE6832CD35994948"
PUBLIC_KEY = HERE / "packaging" / f"RPM-GPG-KEY-{NAME}"
AUTHOR = "Nicolas Vaughan <nicolasvaughan@proton.me>"
PRIVATE_KEY_RE = re.compile(rb"-----BEGIN ([A-Z]+ )*PRIVATE KEY( BLOCK)?-----")
SKIP = re.compile(r"(^|/)(__pycache__|build|dist)(/|$)|\.pyc$")


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd))
    return subprocess.run(cmd, check=True, **kw)


def need(tool: str, package: str) -> None:
    if not shutil.which(tool):
        sys.exit(f"{tool} is missing: sudo dnf install {package}")


def version() -> str:
    init = HERE / "src" / "py_lockkeyboard" / "__init__.py"
    m = re.search(r'^__version__ = "([^"]+)"', init.read_text(), re.M)
    if not m:
        sys.exit(f"no __version__ in {init}")
    return m[1]


def source_files() -> list[str]:
    # -z: los nombres tal cual; sin él, git cita los que no son ASCII
    # ("docs/DESCRIPCI\303\223N_es.md") y quedaban fuera del paquete
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=HERE, capture_output=True, text=True, check=True).stdout
    return sorted(f for f in out.split("\0") if f and not SKIP.search(f) and (HERE / f).is_file())


def make_tarball(ver: str, dest: Path) -> Path:
    files = source_files()
    # un archivo nuevo también se empaqueta: una clave secreta exportada en la carpeta
    # quedaría en el RPM de código, para cualquiera
    secret = [f for f in files if PRIVATE_KEY_RE.search((HERE / f).read_bytes())]
    if secret:
        sys.exit(f"refusing to pack a private key: {' '.join(secret)}")
    tarball = dest / f"{NAME}-{ver}.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        for f in files:
            tar.add(HERE / f, arcname=f"{NAME}-{ver}/{f}")
    return tarball


def signing_fingerprint(key: str) -> str:
    """The fingerprint of key's usable secret key in gpg; exits if there is none."""
    out = subprocess.run(["gpg", "--batch", "--with-colons", "--list-secret-keys", key],
                         capture_output=True, text=True).stdout
    usable = False
    for line in out.splitlines():
        fields = line.split(":")
        if fields[0] == "sec":  # revoked, expired, invalid or disabled keys don't count
            usable = not any(c in fields[1] for c in "reid")
        elif fields[0] == "fpr" and usable:
            return fields[9]
    sys.exit(f"no secret key matching {key} in gpg: import the signing key on this machine")


# Las direcciones que puede mostrar la clave publicada; la primera es la principal
ADDRESSES = ("nivaca@fastmail.com", "nicolasvaughan@proton.me")


def check_identities(colons: str) -> None:
    """Stop unless the key (gpg --with-colons) has the first of ADDRESSES as
    its primary identity, and no address but those."""
    uids = [line.split(":")[9] for line in colons.splitlines() if line.startswith("uid:")]
    # Ninguna identidad con otra dirección
    wrong = [u for u in uids if not any(f"<{a}>" in u for a in ADDRESSES)]
    if wrong:
        sys.exit(f"{PUBLIC_KEY.name}: identities with another address: {wrong}")
    # gpg lists the primary identity first
    if not uids or f"<{ADDRESSES[0]}>" not in uids[0]:
        sys.exit(f"{PUBLIC_KEY.name}: the primary identity must be <{ADDRESSES[0]}>, not {uids[:1] or 'none'}")


def sign_rpms(rpms: list[Path], fingerprint: str, out: Path) -> Path:
    """Sign rpms, export the public key to out, and check every package with only it."""
    run(["rpmsign", "--define", f"_gpg_name {fingerprint}", "--addsign", *map(str, rpms)])
    public = out / PUBLIC_KEY.name
    if fingerprint == SIGNING_KEY and PUBLIC_KEY.exists():
        # The project's key, the one in packaging/, is the one published: the
        # copy in this machine's keyring may carry other identities
        shipped = subprocess.run(["gpg", "--batch", "--with-colons", "--show-keys",
                                  str(PUBLIC_KEY)], capture_output=True, text=True).stdout
        if f"fpr:::::::::{fingerprint}:" not in shipped:
            sys.exit(f"{PUBLIC_KEY.name} is not the key that signed ({fingerprint})")
        check_identities(shipped)
        shutil.copyfile(PUBLIC_KEY, public)
    else:
        # Otra clave (las pruebas, o un fork): se exporta del llavero
        public.write_bytes(subprocess.run(["gpg", "--batch", "--armor", "--export", fingerprint],
                                          capture_output=True, check=True).stdout)
    # como lo comprobará dnf: una base de RPM propia, con solo la clave exportada
    with tempfile.TemporaryDirectory(prefix="rpmkeys-") as db:
        check = ["--dbpath", db, "--define", "_keyring fs",
                 "--define", f"_keyringpath {db}/pubkeys/"]
        subprocess.run(["rpmkeys", *check, "--import", str(public)], check=True)
        for rpm in rpms:
            done = subprocess.run(["rpmkeys", *check, "-K", str(rpm)], capture_output=True,
                                  text=True)
            if done.returncode != 0 or "digests signatures OK" not in done.stdout:
                sys.exit(f"{rpm.name} does not verify with the exported key: "
                         f"{(done.stdout + done.stderr).strip()}")
    print(f"Signed and verified ({fingerprint}):", " ".join(r.name for r in rpms))
    return public


def keep_in_dist(made: Path, pattern: str, root: Path = HERE) -> Path:
    """Copy MADE to dist/, deleting the older files of PATTERN there."""
    # dist/ guarda solo lo más reciente de cada clase: el .rpm y el .tar.gz
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    for old in dist.glob(pattern):
        if old.name != made.name:
            old.unlink()
    shutil.copy2(made, dist / made.name)
    return dist / made.name


def make_spec(ver: str, release: str, dest: Path) -> Path:
    date = datetime.now().strftime("%a %b %d %Y")
    changelog = f"* {date} {AUTHOR} - {ver}-{release}\n- Build from the git working tree"
    spec = (HERE / "packaging" / f"{NAME}.spec.in").read_text()
    spec = spec.replace("@VERSION@", ver).replace("@RELEASE@", release)
    spec = spec.replace("@CHANGELOG@", changelog)
    path = dest / f"{NAME}.spec"
    path.write_text(spec)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--release", default="1", help="RPM release number (default 1)")
    ap.add_argument("--srpm", action="store_true", help="build only the source RPM")
    ap.add_argument("--mock", metavar="CHROOT",
                    help="rebuild the source RPM with mock, e.g. fedora-44-x86_64")
    ap.add_argument("--copr", metavar="PROJECT",
                    help="submit the source RPM to Copr, e.g. nivaca/py-lockkeyboard")
    args = ap.parse_args()

    need("rpmbuild", "rpm-build")
    need("rpmsign", "rpm-sign")
    need("gpg", "gnupg2")
    # la firma se comprueba antes de compilar: si falta la clave, cuesta segundos
    fingerprint = signing_fingerprint(SIGNING_KEY)
    if args.mock:
        need("mock", "mock")
    if args.copr:
        need("copr-cli", "copr-cli")

    ver = version()
    top = BUILD / "rpmbuild"
    shutil.rmtree(top, ignore_errors=True)
    for d in ("SOURCES", "SPECS", "BUILD", "RPMS", "SRPMS"):
        (top / d).mkdir(parents=True)
    tarball = make_tarball(ver, top / "SOURCES")
    spec = make_spec(ver, args.release, top / "SPECS")
    print(f"{NAME} {ver}-{args.release}: {len(source_files())} files in {tarball.name}")

    only_source = args.srpm or args.mock or args.copr
    run(["rpmbuild", "--define", f"_topdir {top}", "-bs" if only_source else "-ba", str(spec)])

    out = BUILD / "rpm"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for rpm in top.glob("*RPMS/**/*.rpm"):
        shutil.copy2(rpm, out)
    sign_rpms(sorted(out.glob("*.rpm")), fingerprint, out)
    srpm = next(out.glob("*.src.rpm"))

    if args.mock:
        run(["mock", "-r", args.mock, "--rebuild", str(srpm), "--resultdir", str(out)])
    if args.copr:
        run(["copr-cli", "build", args.copr, str(srpm)])

    # El RPM binario más nuevo va también a dist/, en lugar de los anteriores (y queda en
    # build/rpm/), y lo mismo el .tar.gz: dist/ guarda el .rpm y el .tar.gz más nuevos
    if not only_source:
        print("Copied to dist/:", keep_in_dist(tarball, f"{NAME}-*.tar.gz").name)
    binary = sorted(r for r in out.glob("*.rpm") if not r.name.endswith(".src.rpm"))
    if binary:
        dist = HERE / "dist"
        dist.mkdir(exist_ok=True)
        for old in dist.glob(f"{NAME}-*.rpm"):
            if not old.name.endswith(".src.rpm"):
                old.unlink()
        for rpm in binary:
            shutil.copy2(rpm, dist)
        print("Copied to", dist, ":", " ".join(r.name for r in binary))

    print("\nPackages in", out)
    for rpm in sorted(out.glob("*.rpm")):
        print("  ", rpm.name)
    binary = [r for r in out.glob("*.noarch.rpm")]
    if binary:
        print(f"\nInstall it with:  sudo dnf install {binary[0]}")


if __name__ == "__main__":
    main()
