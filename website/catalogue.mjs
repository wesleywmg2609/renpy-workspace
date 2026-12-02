import { downloadLink, folderMime } from "./drive.mjs";

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" });
const languageNames = new Intl.DisplayNames(["en"], { type: "language", fallback: "none" });
const versionPattern = /^v?(\d+(?:\.\d+)*)([a-z0-9.+_-]*)$/i;

export function newestFirst(left, right) {
    const [, a, aSuffix] = versionPattern.exec(left);
    const [, b, bSuffix] = versionPattern.exec(right);
    return names.compare(b, a) || Number(Boolean(aSuffix)) - Number(Boolean(bSuffix)) ||
        names.compare(bSuffix, aSuffix) || left.localeCompare(right, "en");
}

function httpsUrl(value) {
    if (typeof value !== "string") return null;
    try {
        const url = new URL(value);
        return url.protocol === "https:" && !url.username && !url.password ? url.href : null;
    } catch {
        return null;
    }
}

export function parseMetadata(data) {
    if (!data || typeof data !== "object" || Array.isArray(data)) return {};
    const text = name => typeof data[name] === "string" ? data[name].trim() : "";
    return {
        coverImage: httpsUrl(data.coverImage),
        officialUrl: httpsUrl(data.officialUrl),
        description: text("description"),
        installation: text("installation"),
    };
}

function patchFromFile(file) {
    if (file.mimeType?.startsWith("application/vnd.google-apps.")) return null;
    const match = /^([a-z]{2,3}(?:-[a-z0-9]{2,8})*)\.zip$/i.exec(file.name);
    if (!match) return null;
    const language = match[1].toLowerCase();
    let languageFilter = language;
    let label;
    try {
        const locale = new Intl.Locale(language);
        const script = locale.language === "zh" ? locale.maximize().script : null;
        if (script === "Hans" || script === "Hant") {
            languageFilter = "zh-" + script.toLowerCase();
            label = script === "Hans" ? "Simplified Chinese" : "Traditional Chinese";
        } else {
            label = languageNames.of(language);
        }
    } catch {
        return null;
    }
    if (!label) return null;
    return { ...file, language, languageFilter, label, download: downloadLink(file) };
}

export async function loadCatalogue(client) {
    const games = [];
    let skippedFolders = 0;
    async function children(folder) {
        try {
            return await client.list(folder);
        } catch (error) {
            if (!error.unavailable) throw error;
            skippedFolders++;
            return [];
        }
    }

    for (const folder of await client.list(client.root)) {
        if (folder.mimeType !== folderMime) continue;
        const entries = await children(folder);
        const releases = [];
        for (const entry of entries) {
            if (entry.mimeType !== folderMime || !versionPattern.test(entry.name)) continue;
            const patches = (await children(entry)).map(patchFromFile).filter(Boolean);
            patches.sort((a, b) => names.compare(a.label, b.label) || a.id.localeCompare(b.id));
            if (patches.length) releases.push({ version: entry.name, patches });
        }
        if (!releases.length) continue;
        releases.sort((a, b) => newestFirst(a.version, b.version));
        const info = entries.find(file => file.name === "metadata.json" &&
            !file.mimeType?.startsWith("application/vnd.google-apps.") &&
            file.capabilities?.canDownload !== false && Number(file.size ?? 0) <= 65536);
        let metadata = {};
        if (info) {
            try {
                metadata = parseMetadata(await client.metadata(info));
            } catch {
                // Metadata is optional. The folder and patches remain usable.
            }
        }
        games.push({ name: folder.name, releases, ...metadata });
    }
    games.sort((a, b) => names.compare(a.name, b.name) || a.name.localeCompare(b.name, "en"));
    return { games, skippedFolders };
}

export function filterCatalogue(games, query, language) {
    const needle = query.trim().toLowerCase();
    return games.filter(game => game.name.toLowerCase().includes(needle)).map(game => ({
        ...game,
        releases: game.releases.map(release => ({
            ...release,
            patches: release.patches.filter(patch => !language || patch.languageFilter === language ||
                patch.language === language),
        })).filter(release => release.patches.length),
    })).filter(game => game.releases.length);
}
