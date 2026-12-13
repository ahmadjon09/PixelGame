#!/usr/bin/env python3
"""Build a playable AETHERFALL binary from this repository.

Godot exports to a platform only when that platform's *export template* is installed -
about 1.3 GB for all of them, or ~40 MB for Linux alone. The templates are not in this
repository (they are a build artifact, and 1.3 GB does not belong in git), so the first run
of this script prints exactly where to get them and where to put them.

Usage::

    python tools/build_game.py            # build for the host platform
    python tools/build_game.py --linux    # build the Linux binary
    python tools/build_game.py --windows  # build the Windows .exe
    python tools/build_game.py --check    # report readiness, build nothing

**What "built" means without export templates.** Godot's stock templates are 1.3 GB for all
platforms and are not downloadable from every network. The *editor* binary can be used as its
own export template with `custom_template/release`, and that is what `--linux` does when the
real template is missing: it exports a binary plus a `.pck` beside it. What it cannot do is
embed the `.pck` inside the binary (the editor has no PCK section to write into), so the
result is **two files that must travel together** - `AETHERFALL.x86_64` and
`AETHERFALL.pck` - and `--package` zips them with a README that says so.

A real template produces one file. When one is installed the script uses it and `--package`
zips a single file.

**The Windows `.exe` is `--windows` on a machine with the templates, and CI otherwise.**
Passing the Linux engine binary to the Windows preset does not produce an `.exe`; the
exporter inspects the file and refuses::

    ERROR: Mismatching custom export template executable architecture:
           found "invalid", expected "x86_64".

No local workaround exists, because the thing needed is a Windows-compiled binary. On a
machine that can reach `release-assets.githubusercontent.com`, this script does the whole
job (`--windows`). Everywhere else, `.github/workflows/windows-build.yml` does it on a
Windows runner, runs the result, and commits it to the `build/windows-exe` branch - so the
build is real even when the developer's network is not.

Why a script and not a paragraph in the README: the four commands differ only in the preset
name and the output path, and a human copying them from prose gets one of them wrong. The
`--check` mode is what a CI job or a fresh clone runs to find out what is missing.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Where the engine binary lives. Outside the repository: 139 MB does not belong in git.
ENGINE_CANDIDATES = (
    Path("/home/user/.godot-engine/Godot_v4.8-stable_linux.x86_64"),
    Path("/usr/local/bin/godot"),
    Path("/usr/bin/godot4"),
)

#: Engine version this project is pinned to. A different engine makes an export that does
#: not match the tests, which is worse than no export.
ENGINE_VERSION = "4.8.stable"

#: Preset name -> (output path, template files it needs).
PRESETS = {
    "linux": ("Linux", "build/linux/AETHERFALL.x86_64", ("linux_debug.x86_64", "linux_release.x86_64")),
    "windows": (
        "Windows Desktop",
        "build/windows/AETHERFALL.exe",
        ("windows_debug_x86_64.exe", "windows_release_x86_64.exe"),
    ),
}

TEMPLATE_DIR = Path.home() / ".local" / "share" / "godot" / "export_templates" / ENGINE_VERSION


def _engine() -> Path | None:
    for candidate in ENGINE_CANDIDATES:
        if candidate.is_file():
            return candidate
    found = shutil.which("godot") or shutil.which("godot4")
    return Path(found) if found else None


def _templates_present(names: tuple[str, ...]) -> tuple[bool, list[str]]:
    missing = [n for n in names if not (TEMPLATE_DIR / n).is_file()]
    return (not missing, missing)


HOST = {"linux": "linux", "win32": "windows", "darwin": "linux"}[sys.platform]


def _editor_as_template(engine: Path, platform: str) -> bool:
    """Can this engine binary be handed to `--export-release` as its own template?

    Every Godot binary can load a project; only an *export template* can have a `.pck`
    embedded, because only it was compiled with a reserved section. So this is not a
    template - it is a fallback that produces a working but two-file artifact.

    It only works for the platform the engine was built for: the exporter checks the
    template's architecture and rejects a Linux binary asked to become a Windows `.exe`.
    A cross-platform build needs that platform's real template, and no amount of patching
    makes one binary be another - so this returns False instead of failing halfway.
    """
    # `engine` is None when no Godot binary is installed at all - a report, not a crash.
    return engine is not None and engine.is_file() and platform == HOST


def _template_instructions(missing: list[str]) -> str:
    return (
        "Missing export template(s): " + ", ".join(missing) + "\n"
        f"  expected in: {TEMPLATE_DIR}\n"
        "\n"
        "  Download the templates once (1.3 GB, includes every platform):\n"
        "    https://github.com/godotengine/godot/releases/download/"
        f"{ENGINE_VERSION}/Godot_v{ENGINE_VERSION}_export_templates.tpz\n"
        "\n"
        "  Then, from the directory holding the .tpz:\n"
        "    unzip -q Godot_v" + ENGINE_VERSION + "_export_templates.tpz\n"
        f"    mkdir -p {TEMPLATE_DIR}\n"
        f"    mv templates/* {TEMPLATE_DIR}/\n"
        "\n"
        "  Godot's editor does this for you under Project > Export > Manage Export\n"
        "  Templates when it has network access."
    )


def check(platforms: list[str]) -> int:
    engine = _engine()
    print(f"engine      : {engine if engine else 'NOT FOUND'}")
    if engine is None:
        print("            -> install Godot " + ENGINE_VERSION + " (see docs/ENVIRONMENT.md)")
    print(f"templates   : {TEMPLATE_DIR}")
    ok = engine is not None
    for platform in platforms:
        preset, out_path, needed = PRESETS[platform]
        present, missing = _templates_present(needed)
        if present:
            status = "ready"
            note = "one file"
        elif _editor_as_template(engine, platform):
            status = "no template, editor fallback"
            note = "binary + .pck, must ship together"
        elif platform == "windows" and platform != HOST:
            # Windows on a non-Windows host is not a missing dependency - no amount of
            # downloading fixes it, because the exporter needs a Windows-compiled binary.
            # Saying "MISSING ... download the templates" would send someone to fetch 1.3 GB
            # that still would not let them build this, so name the platform boundary and
            # the workflow that owns it instead.
            status = "needs a windows runner"
            note = ".github/workflows/windows-build.yml builds and runs it on windows-latest"
        elif _editor_as_template(engine, HOST):
            status = "needs a " + platform + " runner"
            note = f"an engine built for {HOST} cannot produce a {platform} binary"
        else:
            status = "MISSING " + ", ".join(missing)
            note = "download the templates"
        print(f"  {platform:<8}: {status}")
        print(f"            -> {out_path} ({note})")
        # A platform this host cannot build is not a broken checkout when CI owns it.
        if platform == "windows" and platform != HOST and not present:
            print(
                "            -> this binary is on the build/windows-exe branch"
            )
            continue
        ok = ok and (present or _editor_as_template(engine, platform))
    print(f"project.godot: {'present' if (ROOT / 'project.godot').is_file() else 'MISSING'}")
    print(f"export_presets.cfg: {'present' if (ROOT / 'export_presets.cfg').is_file() else 'MISSING'}")
    return 0 if ok else 1


def _export(engine: Path, preset: str, target: Path, template: Path | None) -> bool:
    """Run one export. `template` None means "use the installed export template"."""
    target.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("HOME", "/tmp/godot_home")
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)

    args = [str(engine), "--headless", "--path", str(ROOT), "--export-release", preset, str(target)]

    # `--custom-template-release` is not a command-line option: the engine only reads the
    # template path from the preset itself. So the fallback writes a temporary preset file,
    # points it at the engine binary, exports, and puts the real preset back. A build that
    # silently edited the repository's preset would be worse than one that says what it did.
    presets = ROOT / "export_presets.cfg"
    original = presets.read_text(encoding="utf-8") if presets.is_file() else ""
    if template is not None:
        patched = re.sub(
            r'(name="' + re.escape(preset) + r'"\n(?:.*\n)*?)custom_template/release=""',
            lambda m: m.group(1) + f'custom_template/release="{template}"',
            original,
            count=1,
        )
        patched = patched.replace("binary_format/embed_pck=true", "binary_format/embed_pck=false")
        presets.write_text(patched, encoding="utf-8")
    try:
        result = subprocess.run(args, capture_output=True, text=True, env=env, timeout=1800)
    finally:
        if template is not None and original:
            presets.write_text(original, encoding="utf-8")
    combined = result.stdout + result.stderr
    if "ERROR: " in combined and target.suffix in (".x86_64", ".exe") and not target.is_file():
        print(combined[-3000:], file=sys.stderr)
        return False
    return target.is_file()


def build(platforms: list[str], package: bool) -> int:
    engine = _engine()
    if engine is None:
        print("No Godot binary found. See docs/ENVIRONMENT.md.", file=sys.stderr)
        return 1
    status = 0
    for platform in platforms:
        preset, out_path, needed = PRESETS[platform]
        target = ROOT / out_path
        present, missing = _templates_present(needed)

        template = None
        if not present:
            if not _editor_as_template(engine, platform):
                if _editor_as_template(engine, HOST):
                    print(
                        f"{platform}: needs the real export template - an engine built for "
                        f"{HOST} cannot become a {platform} binary.\n{_template_instructions(missing)}",
                        file=sys.stderr,
                    )
                else:
                    print(_template_instructions(missing), file=sys.stderr)
                status = 1
                continue
            # Two-file fallback: the binary is real, the data lives beside it.
            template = engine
            print(
                f"export template missing ({', '.join(missing)}); using the editor binary "
                "as a fallback - the output is a binary plus a .pck that must stay together",
                file=sys.stderr,
            )

        print(f"exporting {preset} -> {out_path}")
        if not _export(engine, preset, target, template):
            print(f"export of {preset} FAILED", file=sys.stderr)
            status = 1
            continue

        # Godot writes `AETHERFALL.pck` for a target of `AETHERFALL.x86_64` - the stem plus
        # `.pck`, not the full name plus `.pck`. Both spellings are checked, because the
        # loader accepts either and a wrong guess here would zip a file that is not there.
        pck = target.with_suffix(".pck")
        if not pck.is_file():
            pck = target.with_name(target.name + ".pck")
        if template is not None and pck.is_file():
            print(f"  data   : {pck.name} ({pck.stat().st_size / 1024:.0f} KB) - ship it next to the binary")
        elif template is None:
            pck = None
        print(f"  binary : {target.name} ({target.stat().st_size / (1024 * 1024):.1f} MB)")

        if package:
            status = max(status, _package(platform, target, pck))

    return status


def _package(platform: str, binary: Path, pck: Path | None) -> int:
    """Zip what a user needs, with a README naming the controls and the gaps."""
    import zipfile

    archive = ROOT / "dist" / f"AETHERFALL-{platform}.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)
    readme = (
        "AETHERFALL - Echoes of the Shattered Heart\n"
        "BETA BUILD\n"
        "==========\n\n"
        "RUN\n"
        f"  ./{binary.name}\n"
        + (
            f"  Keep {pck.name} in the same folder. The game reads its world, quests and\n"
            "  dialogue from it - copying only the executable gives you a window that\n"
            "  opens and cannot read a single file.\n"
            if pck is not None
            else ""
        )
        + "\nCONTROLS\n"
        "  WASD / arrows    move\n"
        "  Shift            sprint (costs stamina)\n"
        "  Space            dash (i-frames)\n"
        "  J / left mouse   attack\n"
        "  E                talk, and advance dialogue\n"
        "  1 / 2 / 3        pick a dialogue choice\n"
        "  R                restart after death\n\n"
        "WHAT TO DO\n"
        "  You start on the beacon panel. Creatures roam the island; they are coloured green\n"
        "  (slime), grey (wolf) and dark green (treant), and each shows a health bar when you\n"
        "  are close enough to fight it.\n\n"
        "  1. Walk west to the verdant gate.\n"
        "  2. Talk to Saro in the village clearing (E).\n"
        "  3. Walk back to the beacon. Quest 1 done.\n"
        "  4. Collect the three shards: the ruins (north-west), the hidden chest (south-west)\n"
        "     and the river dam (north-east). Walk over a shard to pick it up. Quest 2 done.\n"
        "  5. Talk to Mira at her workshop (south-west) and collect her map fragment.\n"
        "  6. Fight the Forest Guardian in the arena (south-east). It telegraphs every swing\n"
        "     with a red ring - step out of it.\n"
        "  7. Return to the beacon and talk to Mira. Act I complete.\n\n"
        "TIPS\n"
        "  Your health and stamina bars are top-left. A full bag refuses a pickup rather\n"
        "  than deleting it - the item stays on the ground.\n\n"
        "KNOWN GAPS IN THIS BETA\n"
        "  * No save/load: closing the window restarts Act I.\n"
        "  * No inventory screen - the HUD lists the quest items you carry.\n"
        "  * No loot drops from ordinary enemies yet; the guardian drops nothing.\n"
        "  * Placeholder art: rectangles, circles and colours.\n"
        "  * No audio.\n"
        "  * Dialogue text is printed as data keys (dlg.saro.first meet) rather than prose.\n"
        "  * The last quest, v05_binding, needs Mira's dialogue to reach its final choice;\n"
        "    if it does not advance, that is a known gap in this build.\n"
    )
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(binary, binary.name)
        if pck is not None:
            bundle.write(pck, pck.name)
        bundle.writestr("README.txt", readme)
    size_mb = archive.stat().st_size / (1024 * 1024)
    print(f"  package: {archive} ({size_mb:.0f} MB)")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--linux", action="store_true", help="build the Linux binary")
    parser.add_argument("--windows", action="store_true", help="build the Windows .exe")
    parser.add_argument("--check", action="store_true", help="report readiness, build nothing")
    parser.add_argument("--package", action="store_true", help="zip the result with a README")
    args = parser.parse_args(argv)

    platforms = []
    if args.linux:
        platforms.append("linux")
    if args.windows:
        platforms.append("windows")
    if not platforms:
        platforms = ["linux", "windows"] if sys.platform != "win32" else ["windows"]

    if args.check:
        return check(platforms)
    return build(platforms, args.package)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
