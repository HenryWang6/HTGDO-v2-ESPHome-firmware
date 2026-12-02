import hashlib
import json
import shutil
from pathlib import Path

import pytest

from scripts.pages_channels import PROTOCOLS, assemble_pages, asset_names, select_channels, verify_release


STATIC = Path(__file__).resolve().parents[1] / "static"
OFFICIAL = "htgdo-v2.2-esphome-4"
PRERELEASE = "htgdo-v2-esphome-10"


def release(tag, *, prerelease=False, draft=False, missing=None):
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "assets": [{"name": name} for name in asset_names(tag) - {missing}],
    }


def write_checksums(directory, tag):
    lines = [
        f"{hashlib.sha256((directory / name).read_bytes()).hexdigest()}  {name}"
        for name in sorted(asset_names(tag) - {"SHA256SUMS"})
    ]
    (directory / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def make_assets(directory, tag):
    directory.mkdir()
    for slug, name in PROTOCOLS.items():
        factory = f"{tag}-{slug}.factory.bin"
        ota = f"{tag}-{slug}.ota.bin"
        (directory / factory).write_bytes(factory.encode())
        (directory / ota).write_bytes(ota.encode())
        (directory / f"{slug}-manifest.json").write_text(json.dumps({
            "name": name,
            "version": tag,
            "builds": [{
                "chipFamily": "ESP32",
                "parts": [{"offset": 0, "path": factory}],
                "ota": {"path": ota},
            }],
        }))
    write_checksums(directory, tag)


def test_selects_across_both_tag_families_in_number_order():
    assert select_channels([
        release("htgdo-v2-esphome-3"),
        release("htgdo-v2.2-esphome-9", prerelease=True),
        release("htgdo-v2-esphome-11", prerelease=True, draft=True),
        release("htgdo-v2.2-esphome-12", prerelease=True, missing="secplus2-manifest.json"),
        release("htgdo-v2-esphome-099", prerelease=True),
        release("htgdo-v2-esphome-0", prerelease=True),
        release(OFFICIAL),
        release(PRERELEASE, prerelease=True),
    ]) == (OFFICIAL, PRERELEASE)


def test_tied_official_versions_prefer_unified_tag():
    unified = "htgdo-v2-esphome-4"
    records = [release(unified), release(OFFICIAL)]
    assert select_channels(records) == select_channels(reversed(records)) == (unified, None)


def test_ignores_prereleases_at_or_below_the_official_version():
    assert select_channels([
        release(OFFICIAL),
        release("htgdo-v2.2-esphome-3", prerelease=True),
        release("htgdo-v2-esphome-4", prerelease=True),
    ]) == (OFFICIAL, None)


def test_requires_a_complete_official_release():
    with pytest.raises(ValueError, match="No official"):
        select_channels([release(OFFICIAL, missing="SHA256SUMS"), release(PRERELEASE, prerelease=True)])


@pytest.mark.parametrize("with_prerelease", [False, True])
def test_assembly_preserves_asset_paths_and_writes_channel_manifest_names(tmp_path, with_prerelease):
    releases = [release(OFFICIAL)]
    channels = {OFFICIAL: ""}
    if with_prerelease:
        releases.append(release(PRERELEASE, prerelease=True))
        channels[PRERELEASE] = "prerelease-"

    for tag in channels:
        make_assets(tmp_path / tag, tag)

    def download(tag, directory):
        shutil.copytree(tmp_path / tag, directory, dirs_exist_ok=True)

    output = tmp_path / "pages"
    assemble_pages(releases, STATIC, output, download)
    expected = {"index.html", "yellow_learn_button.jpg", "purple_learn_button.jpg"}
    for tag, prefix in channels.items():
        for slug in PROTOCOLS:
            manifest_name = f"{slug}-manifest.json"
            path = output / f"{prefix}{manifest_name}"
            assert path.read_bytes() == (tmp_path / tag / manifest_name).read_bytes()
            manifest = json.loads(path.read_text())
            assert manifest["version"] == tag
            build = manifest["builds"][0]
            for name in (build["parts"][0]["path"], build["ota"]["path"]):
                assert (output / name).read_bytes() == (tmp_path / tag / name).read_bytes()
                expected.add(name)
            expected.add(path.name)
    assert {path.name for path in output.iterdir()} == expected


def test_missing_asset_and_corrupt_checksum_are_rejected(tmp_path):
    source = tmp_path / OFFICIAL
    make_assets(source, OFFICIAL)
    binary = source / f"{OFFICIAL}-secplus2.ota.bin"
    binary.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_release(source, OFFICIAL)

    binary.unlink()
    with pytest.raises(ValueError, match=f"missing=.*{binary.name}"):
        verify_release(source, OFFICIAL)


def test_wrong_protocol_manifest_version_is_rejected_even_with_valid_checksums(tmp_path):
    source = tmp_path / OFFICIAL
    make_assets(source, OFFICIAL)
    manifest = source / "secplus2-manifest.json"
    data = json.loads(manifest.read_text())
    data["version"] = PRERELEASE
    manifest.write_text(json.dumps(data))
    write_checksums(source, OFFICIAL)
    with pytest.raises(ValueError, match="Invalid secplus2 manifest"):
        verify_release(source, OFFICIAL)
