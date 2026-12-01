const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "../static/index.html"), "utf8");
const script = html.match(/<script type="module">([\s\S]*?)<\/script>/)[1]
    .replace(/^\s*import ".+?";/m, "");
const officialTag = "htgdo-v2.2-esphome-9";
const prereleaseTag = "htgdo-v2-esphome-10";
const base = "https://installer.example/firmware/";
const names = { secplus2: "Security+ 2.0", secplus1: "Security+ 1.0" };

function manifest(version, protocol) {
    return {
        name: names[protocol],
        version,
        builds: [{
            chipFamily: "ESP32",
            parts: [{ offset: 0, path: `${version}-${protocol}.factory.bin` }],
            ota: { path: `${version}-${protocol}.ota.bin` },
        }],
    };
}

function element(properties = {}) {
    const attributes = new Map();
    const classes = new Set(["hidden"]);
    const listeners = new Map();
    return {
        attributes,
        classList: { add: (name) => classes.add(name), remove: (name) => classes.delete(name) },
        hidden: true,
        disabled: true,
        addEventListener(name, listener) { listeners.set(name, listener); },
        change() { listeners.get("change")?.(); },
        setAttribute(name, value) { attributes.set(name, value); },
        removeAttribute(name) {
            attributes.delete(name);
            if (name === "href") delete this.href;
        },
        ...properties,
    };
}

function setup(releases = {}) {
    const protocols = Object.keys(names).map((protocol) => element({
        value: protocol,
        checked: protocol === "secplus2",
        dataset: { manifest: `${protocol}-manifest.json`, firmwareIds: `htgdo.${protocol},htgdo.v2_2_${protocol},htgdo.v2_5_${protocol}` },
        closest: () => ({ querySelector: () => ({ textContent: names[protocol] }) }),
    }));

    const elements = {
        "#install-button": element(),
        "#connect-button": element(),
        "#download-ota": element(),
        "#version-status": element(),
        "#version-label": element(),
        "#release-version": element(),
        "#prerelease-option": element(),
        "#include-prerelease": element({ checked: true }),
    };
    const ready = vm.runInNewContext(`(async () => { ${script} })()`, {
        document: {
            querySelector: (selector) => elements[selector],
            querySelectorAll: () => protocols,
        },
        fetch: async (file, options) => {
            assert.equal(options.cache, "no-store");
            const data = await releases[file];
            return data ? { ok: true, json: async () => data } : { ok: false, status: 404 };
        },
        window: { location: { href: base } },
        console: { error() {} },
        URL,
    });
    return { elements, protocols, ready };
}

function manifests(official, prerelease) {
    return Object.fromEntries(Object.keys(names).flatMap((protocol) => [
        [`${protocol}-manifest.json`, official && manifest(official, protocol)],
        [`prerelease-${protocol}-manifest.json`, prerelease && manifest(prerelease, protocol)],
    ]));
}

function assertSelection(elements, tag, protocol, prerelease = false) {
    assert.equal(elements["#connect-button"].disabled, false);
    assert.equal(
        elements["#install-button"].attributes.get("manifest"),
        `${prerelease ? "prerelease-" : ""}${protocol}-manifest.json`,
    );
    assert.equal(elements["#download-ota"].href, `${base}${tag}-${protocol}.ota.bin`);
    assert.equal(elements["#release-version"].textContent, tag + (prerelease ? " (pre-release)" : ""));
}

test("channel and protocol selections independently update USB, OTA, and displayed version", async () => {
    const { elements, protocols, ready } = setup(manifests(officialTag, prereleaseTag));
    await ready;
    assert.equal(elements["#prerelease-option"].hidden, false);
    const checkbox = elements["#include-prerelease"];
    assert.equal(checkbox.checked, false);
    assertSelection(elements, officialTag, "secplus2");
    const { checkSameFirmware } = elements["#install-button"].overrides;
    assert.equal(checkSameFirmware(manifest(officialTag, "secplus2"), { firmware: "HTGDO.SECPLUS2" }), true);

    checkbox.checked = true;
    checkbox.change();
    assertSelection(elements, prereleaseTag, "secplus2", true);
    protocols[0].checked = false;
    protocols[1].checked = true;
    protocols[1].change();
    assertSelection(elements, prereleaseTag, "secplus1", true);
    assert.equal(checkSameFirmware(manifest(prereleaseTag, "secplus1"), { firmware: "htgdo.v2_2_secplus1" }), true);
    assert.equal(checkSameFirmware(manifest(prereleaseTag, "secplus1"), { firmware: "htgdo.secplus2" }), false);
    assert.equal(checkSameFirmware(manifest(prereleaseTag, "secplus1"), {}), false);

    checkbox.checked = false;
    checkbox.change();
    assertSelection(elements, officialTag, "secplus1");
});

test("accepts current and legacy identities for the selected protocol on both channels", async () => {
    const { elements, protocols, ready } = setup(manifests(officialTag, prereleaseTag));
    await ready;
    const { checkSameFirmware } = elements["#install-button"].overrides;
    const checkbox = elements["#include-prerelease"];
    for (const [tag, prerelease] of [[officialTag, false], [prereleaseTag, true]]) {
        checkbox.checked = prerelease;
        checkbox.change();
        for (const input of protocols) {
            protocols.forEach((candidate) => { candidate.checked = candidate === input; });
            input.change();
            assertSelection(elements, tag, input.value, prerelease);
            const selected = manifest(tag, input.value);
            for (const prefix of ["htgdo.", "htgdo.v2_2_", "htgdo.v2_5_"]) {
                const other = protocols.find((candidate) => candidate !== input).value;
                assert.equal(checkSameFirmware(selected, { firmware: prefix + input.value }), true);
                assert.equal(checkSameFirmware(selected, { firmware: prefix + other }), false);
            }
        }
    }
});

test("missing, mismatched, malformed, and older prereleases leave official available", async () => {
    const supported = manifests(officialTag, prereleaseTag);
    for (const releases of [
        manifests(officialTag),
        manifests(officialTag, "htgdo-v2-esphome-8"),
        manifests(officialTag, "htgdo-v2-esphome-9"),
        manifests(officialTag, "htgdo-v2-esphome-010"),
        { ...supported, "prerelease-secplus1-manifest.json": null },
        { ...supported, "prerelease-secplus1-manifest.json": manifest("htgdo-v2-esphome-11", "secplus1") },
        { ...supported, "prerelease-secplus1-manifest.json": { name: names.secplus1, version: prereleaseTag } },
    ]) {
        const { elements, ready } = setup(releases);
        await ready;
        assert.equal(elements["#prerelease-option"].hidden, true);
        assertSelection(elements, officialTag, "secplus2");
    }
});

test("a missing or invalid official protocol manifest keeps installation unavailable", async () => {
    const supported = manifests(officialTag, prereleaseTag);
    const wrongOta = manifest(officialTag, "secplus1");
    wrongOta.builds[0].ota.path = "wrong.ota.bin";
    for (const invalid of [null, wrongOta, manifest("htgdo-v2.2-esphome-8", "secplus1")]) {
        const { elements, protocols, ready } = setup({ ...supported, "secplus1-manifest.json": invalid });
        await ready;
        assert.equal(elements["#prerelease-option"].hidden, true);
        assert.equal(elements["#connect-button"].disabled, true);
        assert.equal(elements["#install-button"].attributes.has("manifest"), false);
        assert.equal(elements["#download-ota"].href, undefined);
        assert.ok(protocols.every((input) => input.disabled));
    }
});

test("a slow preview manifest keeps Connect and both protocols disabled until the first render", async () => {
    let resolvePreview;
    const pendingPreview = new Promise((resolve) => { resolvePreview = resolve; });
    const releases = manifests(officialTag, prereleaseTag);
    releases["prerelease-secplus1-manifest.json"] = pendingPreview;
    const { elements, protocols, ready } = setup(releases);

    await new Promise(setImmediate);
    assert.equal(elements["#connect-button"].disabled, true);
    assert.ok(protocols.every((input) => input.disabled));
    assert.equal(elements["#prerelease-option"].hidden, true);
    assert.equal(elements["#install-button"].attributes.has("manifest"), false);
    assert.equal(elements["#download-ota"].href, undefined);

    resolvePreview(manifest(prereleaseTag, "secplus1"));
    await ready;
    assert.equal(elements["#prerelease-option"].hidden, false);
    assert.equal(elements["#include-prerelease"].checked, false);
    assert.ok(protocols.every((input) => !input.disabled));
    assertSelection(elements, officialTag, "secplus2");
});
