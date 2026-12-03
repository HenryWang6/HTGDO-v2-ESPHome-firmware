from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_ACTION = (
    "ratgdo/esphome-build-action@"
    "69cd483b363e218e220cd805ee2fe8a5324c6f77"
)


def test_ci_runs_tests_and_two_firmware_builds_without_publishing():
    workflow = (REPO_ROOT / ".github/workflows/ci.yml").read_text()

    assert workflow.count(BUILD_ACTION) == 1
    matrix = yaml.safe_load(workflow)["jobs"]["build"]["strategy"]["matrix"]
    assert matrix["firmware"] == [
        {"file": "htgdo_v2_secplus2.yaml", "hardware": "v2", "name": "Security+ 2.0"},
        {"file": "htgdo_v2_secplus1.yaml", "hardware": "v2", "name": "Security+ 1.0"},
    ]
    assert "actions/upload-artifact" not in workflow
    assert "manifest_filename" not in workflow
    assert "Prepare CI artifact" not in workflow


def test_ci_and_release_use_esphome_2026_10_2():
    ci = yaml.load(
        (REPO_ROOT / ".github/workflows/ci.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    release = yaml.load(
        (REPO_ROOT / ".github/workflows/release.yml").read_text(),
        Loader=yaml.BaseLoader,
    )

    assert ci["env"]["ESPHOME_VERSION"] == "2026.10.2"
    assert release["on"]["workflow_dispatch"]["inputs"]["esphome_version"]["default"] == "2026.10.2"


def test_release_injects_and_validates_binary_project_metadata():
    workflow = (REPO_ROOT / ".github/workflows/release.yml").read_text()

    assert workflow.count(BUILD_ACTION) == 1
    assert "scripts/create_release_config.py" in workflow
    assert "^htgdo-v2-esphome-[1-9][0-9]*$" in workflow
    matrix = yaml.safe_load(workflow)["jobs"]["build"]["strategy"]["matrix"]
    assert [(target["file"], target["project_name"]) for target in matrix["firmware"]] == [
        ("htgdo_v2_secplus2.yaml", "htgdo.secplus2"),
        ("htgdo_v2_secplus1.yaml", "htgdo.secplus1"),
    ]
    assert "steps.esphome-build.outputs.project-name" in workflow
    assert "steps.esphome-build.outputs.project-version" in workflow
    assert 'PROJECT_VERSION: ${{ steps.esphome-build.outputs.project-version }}' in workflow
    assert 'if [ "${PROJECT_VERSION}" != "${RELEASE_TAG}" ]' in workflow
    assert '"version": $version' in workflow


def test_release_uses_friendly_manifest_names_and_concise_assets():
    workflow = (REPO_ROOT / ".github/workflows/release.yml").read_text()

    assert "name: Security+ 2.0" in workflow
    assert "name: Security+ 1.0" in workflow
    assert "manifest_filename: secplus2-manifest.json" in workflow
    assert "manifest_filename: secplus1-manifest.json" in workflow
    assert 'factory_name="${RELEASE_TAG}-${SLUG}.factory.bin"' in workflow
    assert 'ota_name="${RELEASE_TAG}-${SLUG}.ota.bin"' in workflow
    assert '"new_install_improv_wait_time": 15' in workflow
    assert '"new_install_prompt_erase": true' in workflow
    assert '"home_assistant_domain": "esphome"' in workflow
    assert ".parts[0].path = $factory" in workflow
    assert ".ota.path = $ota" in workflow
    assert "new_install_skip_erase" not in workflow
    assert "name: ${{ needs.preflight.outputs.release_tag }}" in workflow
    assert "static/header.png" not in workflow


def test_prerelease_publication_and_promotion_share_the_pages_job():
    workflow = yaml.load(
        (REPO_ROOT / ".github/workflows/release.yml").read_text(),
        Loader=yaml.BaseLoader,
    )

    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert inputs["operation"]["options"] == ["publish_prerelease", "promote", "sync_pages"]
    assert inputs["operation"]["default"] == "publish_prerelease"
    assert inputs["release_tag"]["required"] == "false"

    jobs = workflow["jobs"]
    for job in ("test", "build", "prepare", "release"):
        assert jobs[job]["if"] == "inputs.operation == 'publish_prerelease'"
    assert jobs["release"]["needs"] == ["preflight", "prepare"]
    create = jobs["release"]["steps"][-1]
    assert create["with"]["prerelease"] == "true"
    assert create["with"]["target_commitish"] == "${{ github.sha }}"

    promote = jobs["promote"]
    assert promote["if"] == "inputs.operation == 'promote'"
    assert promote["needs"] == "preflight"
    script = promote["steps"][-1]["run"]
    for check in (".tagName", ".isDraft", ".isPrerelease", ".targetCommitish", "git rev-list"):
        assert check in script
    assert script.index("gh release download") < script.index("verify-release")
    assert script.index("verify-release") < script.index("gh release edit")
    assert "--prerelease=false --latest" in script

    assert jobs["pages"]["needs"] == ["preflight", "release", "promote"]
    assert "inputs.operation == 'sync_pages'" in jobs["pages"]["if"]
    assert "needs.release.result == 'success'" in jobs["pages"]["if"]
    assert "needs.promote.result == 'success'" in jobs["pages"]["if"]
    assert jobs["deploy"]["needs"] == "pages"
    assert "!cancelled() && needs.pages.result == 'success'" in jobs["deploy"]["if"]


def test_release_runs_are_serialized_before_updating_pages():
    workflow = yaml.load(
        (REPO_ROOT / ".github/workflows/release.yml").read_text(),
        Loader=yaml.BaseLoader,
    )

    assert workflow["concurrency"] == {
        "group": "htgdo-v2-esphome-release",
        "cancel-in-progress": "false",
    }


def test_ci_and_release_build_checkout_local_sources():
    ci = (REPO_ROOT / ".github/workflows/ci.yml").read_text()
    release = (REPO_ROOT / ".github/workflows/release.yml").read_text()

    assert "scripts/update_refs_for_ci.py" in ci
    assert "scripts/update_refs_for_ci.py" in release
