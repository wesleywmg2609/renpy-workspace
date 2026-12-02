import assert from "node:assert/strict";
import test from "node:test";
import { filterCatalogue, loadCatalogue, newestFirst, parseMetadata } from "../website/catalogue.mjs";
import { downloadLink, driveClient, folderMime } from "../website/drive.mjs";

const config = { rootFolderId: "root-id", rootResourceKey: "root-key", apiKey: "public-test-key" };
const folder = (id, name, resourceKey) => ({ id, name, mimeType: folderMime, resourceKey });
const file = (id, name, properties = {}) => ({ id, name, mimeType: "application/zip", ...properties });
const response = (data, status = 200) => Response.json(data, { status });

test("Drive discovery follows pagination and resource keys, and refreshes without deployment", async () => {
    const requests = [];
    const versions = [
        folder("old", "0.9"), folder("latest", "0.10", "version-key"), folder("empty", "1.0"),
        folder("notes", "Extras"), file("metadata", "metadata.json", { resourceKey: "metadata-key" }),
    ];
    const latest = [file("tw-zip", "zh-tw.zip", { size: "1000", modifiedTime: "2026-01-01T13:00:00Z" }),
        file("readme", "README.zip"), file("shortcut", "en.zip", { mimeType: "application/vnd.google-apps.shortcut" })];
    const client = driveClient(config, async (url, options) => {
        requests.push([url, options]);
        if (url.pathname.endsWith("/metadata")) {
            assert.equal(url.searchParams.get("alt"), "media");
            assert.equal(options.headers["X-Goog-Drive-Resource-Keys"], "metadata/metadata-key");
            return response({ description: "A game", installation: "Extract into game/", officialUrl: "https://example.org/game" });
        }
        const parent = url.searchParams.get("q").split("'")[1];
        switch (parent) {
        case "root-id":
            assert.equal(options.headers["X-Goog-Drive-Resource-Keys"], "root-id/root-key");
            if (url.searchParams.has("pageToken")) {
                assert.equal(url.searchParams.get("pageToken"), "next");
                return response({ files: [folder("hidden", "Unavailable Game")] });
            }
            return response({ files: [folder("game", "Harbor", "game-key"), file("stray", "en.zip")], nextPageToken: "next" });
        case "hidden":
            return response({}, 404);
        case "game":
            assert.equal(options.headers["X-Goog-Drive-Resource-Keys"], "game/game-key");
            return response({ files: versions });
        case "latest":
            assert.equal(options.headers["X-Goog-Drive-Resource-Keys"], "latest/version-key");
            return response({ files: latest });
        case "old":
            return response({ files: [file("cn-zip", "zh-cn.zip", { capabilities: { canDownload: false } })] });
        case "empty":
            return response({ files: [] });
        default:
            assert.fail("Unexpected folder " + parent);
        }
    });

    const first = await loadCatalogue(client);
    const [game] = first.games;
    assert.equal(first.skippedFolders, 1);
    assert.equal(game.name, "Harbor");
    assert.equal(game.description, "A game");
    assert.deepEqual(game.releases.map(release => release.version), ["0.10", "0.9"]);
    assert.equal(game.releases[0].patches.length, 1);
    assert.equal(game.releases[0].patches[0].language, "zh-tw");
    assert.equal(game.releases[0].patches[0].label, "Traditional Chinese");
    assert.equal(game.releases[1].patches[0].label, "Simplified Chinese");
    assert.equal(game.releases[0].patches[0].size, "1000");
    assert.equal(game.releases[0].patches[0].modifiedTime, "2026-01-01T13:00:00Z");
    assert.equal(game.releases[1].patches[0].download, null);
    assert.deepEqual(filterCatalogue(first.games, "no match", ""), []);
    assert.deepEqual(filterCatalogue(first.games, " HarB ", "zh-cn")[0].releases.map(release => release.version), ["0.9"]);

    latest.push(file("new-upload", "fr.zip"), file("hans-zip", "zh-hans.zip"));
    const second = await loadCatalogue(client);
    assert.equal(filterCatalogue(second.games, "", "fr")[0].releases[0].patches[0].id, "new-upload");
    assert.deepEqual(filterCatalogue(second.games, "", "zh-hans")[0].releases
        .map(release => release.patches.map(patch => patch.label)), [["Simplified Chinese"], ["Simplified Chinese"]]);
    latest.shift();
    const third = await loadCatalogue(client);
    assert.deepEqual(filterCatalogue(third.games, "", "zh-tw"), []);
    assert(requests.every(([url, options]) => !url.searchParams.has("key") &&
        options.headers["X-Goog-Api-Key"] === config.apiKey && options.cache === "no-store"));
});

test("version folders sort naturally, with stable releases first", () => {
    assert.deepEqual(["1.2", "1.10-beta2", "1.10-beta10", "1.10", "v2.0"].sort(newestFirst),
        ["v2.0", "1.10", "1.10-beta10", "1.10-beta2", "1.2"]);
});

test("metadata rejects invalid links and falls back when absent or unreadable", async () => {
    assert.deepEqual(parseMetadata(null), {});
    assert.deepEqual(parseMetadata({ coverImage: "javascript:alert(1)", officialUrl: "http://example.org",
        description: 123, installation: " instructions " }),
    { coverImage: null, officialUrl: null, description: "", installation: "instructions" });
    assert.equal(parseMetadata({ coverImage: "https://example.org/cover.jpg" }).coverImage, "https://example.org/cover.jpg");

    const root = folder("root", "Root");
    const all = {
        root: [folder("bad", "Bad"), folder("absent", "Absent")],
        bad: [folder("v1", "1.0"), file("invalid-json", "metadata.json")],
        absent: [folder("v1", "1.0")],
        v1: [file("english", "en.zip")],
    };
    const catalogue = await loadCatalogue({ root, list: async parent => all[parent.id],
        metadata: async () => { throw new SyntaxError("Invalid JSON"); } });
    assert.deepEqual(catalogue.games.map(game => [game.name, game.description]), [
        ["Absent", undefined], ["Bad", undefined],
    ]);
});

test("handles empty results, unavailable roots, API failures and quota limits", async () => {
    const empty = await loadCatalogue(driveClient(config, async () => response({})));
    assert.deepEqual(empty, { games: [], skippedFolders: 0 });
    for (const [status, data, message] of [
        [429, {}, /rate limiting/],
        [403, { error: { errors: [{ reason: "dailyLimitExceeded" }] } }, /rate limiting/],
        [404, {}, /HTTP 404/],
        [500, {}, /HTTP 500/],
    ]) {
        await assert.rejects(loadCatalogue(driveClient(config, async () => response(data, status))), message);
    }
    await assert.rejects(loadCatalogue(driveClient(config, async () => { throw new Error("offline"); })), /could not be reached/);
    assert.throws(() => driveClient({}), /public Drive folder ID/);
});

test("downloads use public Drive URLs with resource keys and no credentials", () => {
    const direct = "https://drive.google.com/uc?id=abc&resourcekey=existing";
    assert.equal(downloadLink({ id: "abc", webContentLink: direct, resourceKey: "other" }), direct);
    const fallback = new URL(downloadLink({ id: "abc", webContentLink: "https://drive.google.com.evil.test/download",
        resourceKey: "test-key" }));
    assert.equal(fallback.origin, "https://drive.google.com");
    assert.deepEqual(Object.fromEntries(fallback.searchParams), { export: "download", id: "abc", resourcekey: "test-key" });
    assert.equal(downloadLink({ id: "abc", capabilities: { canDownload: false } }), null);
});
