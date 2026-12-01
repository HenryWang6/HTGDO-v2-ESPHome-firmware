"""Verify ESPHome release assets and assemble the Web Installer channels."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


TAG_PATTERN = re.compile(r"htgdo-v2(?:\.2)?-esphome-([1-9][0-9]*)")
PROTOCOLS = {"secplus1": "Security+ 1.0", "secplus2": "Security+ 2.0"}


def asset_names(tag):
    return {
        filename
        for slug in PROTOCOLS
        for filename in (
            f"{slug}-manifest.json",
            f"{tag}-{slug}.factory.bin",
            f"{tag}-{slug}.ota.bin",
        )
    } | {"SHA256SUMS"}


def select_channels(releases):
    candidates = {False: [], True: []}
    for release in releases:
        tag = release["tag_name"]
        match = TAG_PATTERN.fullmatch(tag)
        if release["draft"] or not match:
            continue
        assets = {asset["name"] for asset in release["assets"]}
        if asset_names(tag) <= assets:
            candidates[release["prerelease"]].append((int(match[1]), tag))

    def newest(candidates):
        # If both tag families have the same release number, prefer the unified tag.
        return max(candidates, key=lambda item: (item[0], item[1].startswith("htgdo-v2-")))

    official = candidates[False]
    if not official:
        raise ValueError("No official ESPHome release has all required assets")
    official_number, official_tag = newest(official)
    newer = [candidate for candidate in candidates[True] if candidate[0] > official_number]
    return official_tag, newest(newer)[1] if newer else None


def verify_release(directory, tag):
    if not TAG_PATTERN.fullmatch(tag):
        raise ValueError(f"Invalid ESPHome release tag: {tag}")
    expected = asset_names(tag)
    actual = {path.name for path in directory.iterdir() if path.is_file()}
    if actual != expected:
        raise ValueError(
            f"Release asset mismatch; missing={sorted(expected - actual)}, extra={sorted(actual - expected)}"
        )

    remaining = expected - {"SHA256SUMS"}
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        digest, separator, filename = line.partition("  ")
        if not separator or filename not in remaining:
            raise ValueError(f"Invalid or duplicate SHA256SUMS entry: {line}")
        with (directory / filename).open("rb") as asset:
            expected_digest = hashlib.file_digest(asset, "sha256").hexdigest()
        if digest != expected_digest:
            raise ValueError(f"SHA-256 mismatch: {filename}")
        remaining.remove(filename)
    if remaining:
        raise ValueError("SHA256SUMS does not cover every release asset")

    for slug, name in PROTOCOLS.items():
        manifest = json.loads((directory / f"{slug}-manifest.json").read_text())
        builds = manifest.get("builds")
        if (
            manifest.get("name") != name
            or manifest.get("version") != tag
            or not isinstance(builds, list)
            or len(builds) != 1
        ):
            raise ValueError(f"Invalid {slug} manifest name, version, or builds")
        build = builds[0]
        if (
            build.get("chipFamily") != "ESP32"
            or build.get("parts") != [{"path": f"{tag}-{slug}.factory.bin", "offset": 0}]
            or (build.get("ota") or {}).get("path") != f"{tag}-{slug}.ota.bin"
        ):
            raise ValueError(f"Invalid {slug} manifest firmware paths")


def assemble_pages(releases, static, output, download):
    official, prerelease = select_channels(releases)
    channels = [(official, "")]
    if prerelease:
        channels.append((prerelease, "prerelease-"))

    with TemporaryDirectory() as scratch:
        downloads = Path(scratch)
        for tag, _ in channels:
            directory = downloads / tag
            directory.mkdir()
            download(tag, directory)
            verify_release(directory, tag)

        output.mkdir(parents=True, exist_ok=False)
        for name in ("index.html", "yellow_learn_button.jpg", "purple_learn_button.jpg"):
            shutil.copy2(static / name, output / name)
        for tag, prefix in channels:
            for name in sorted(asset_names(tag) - {"SHA256SUMS"}):
                destination = f"{prefix}{name}" if name.endswith(".json") else name
                shutil.copy2(downloads / tag / name, output / destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-release")
    verify.add_argument("--directory", type=Path, required=True)
    verify.add_argument("--tag", required=True)
    pages = commands.add_parser("assemble")
    pages.add_argument("--repo", required=True)
    pages.add_argument("--output", type=Path, default=Path("pages"))
    args = parser.parse_args()

    if args.command == "verify-release":
        verify_release(args.directory, args.tag)
        return

    def download(tag, directory):
        command = ["gh", "release", "download", tag, "--repo", args.repo, "--dir", str(directory)]
        for name in sorted(asset_names(tag)):
            command.extend(("--pattern", name))
        subprocess.run(command, check=True)

    releases = [release for page in json.load(sys.stdin) for release in page]
    assemble_pages(releases, Path("static"), args.output, download)


if __name__ == "__main__":
    main()
