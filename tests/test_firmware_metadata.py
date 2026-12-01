from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("protocol", ["secplus1", "secplus2"])
def test_htgdo_configs_use_stable_identity_and_dev_version(protocol):
    filename = f"htgdo_v2_{protocol}.yaml"
    assert (REPO_ROOT / filename).readlink() == Path("static") / filename

    for directory in (REPO_ROOT, REPO_ROOT / "static"):
        config = yaml.safe_load((directory / filename).read_text())
        assert config["substitutions"]["firmware_version"] == "dev"
        assert config["substitutions"]["id_prefix"] == "htgdov22"
        assert config["substitutions"]["friendly_name"] == "HTGDO-v2"
        assert config["esphome"]["name"] == "garage-door"
        assert config["esphome"]["project"] == {
            "name": f"htgdo.{protocol}",
            "version": "${firmware_version}",
        }
        assert config["esphome"]["min_version"] == "2026.10.2"
        assert config["improv_ble"] == {"authorizer": "none"}
        assert "esp32_improv" not in config
        assert any(button["platform"] == "factory_reset" for button in config["button"])
        assert config["ratgdo"] == {"input_obst_pin": "GPIO4", "obst_sleep_low": True}

        number_types = {number.get("type") for number in config.get("number", [])}
        assert ("rolling_code_counter" in number_types) == (protocol == "secplus2")


@pytest.mark.parametrize("protocol", ["secplus1", "secplus2"])
def test_shipped_v22_adopt_path_forwards_to_unified_config(protocol):
    filename = f"htgdo_v2_2_{protocol}.yaml"
    path = REPO_ROOT / "static" / filename
    assert (REPO_ROOT / filename).readlink() == Path("static") / filename
    assert path.is_file()
    assert not path.is_symlink()

    assert yaml.safe_load(path.read_text()) == {
        "packages": {
            "htgdo_v2_unified": {
                "url": "https://github.com/HenryWang6/HTGDO-v2-ESPHome-firmware",
                "ref": "main",
                "files": [f"static/htgdo_v2_{protocol}.yaml"],
                "refresh": "1s",
            }
        }
    }


@pytest.mark.parametrize("protocol", ["secplus1", "secplus2"])
def test_unreleased_v25_configs_were_removed(protocol):
    for directory in (REPO_ROOT, REPO_ROOT / "static"):
        path = directory / f"htgdo_v2_5_{protocol}.yaml"
        assert not path.exists()
        assert not path.is_symlink()


def test_esphome_version_sensor_is_not_labeled_as_firmware_release():
    base_config = (REPO_ROOT / "base_htgdo.yaml").read_text()

    assert 'name: "ESPHome Version"' in base_config
    assert 'name: "Firmware Version"' not in base_config
