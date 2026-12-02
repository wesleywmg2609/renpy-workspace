const filesEndpoint = "https://www.googleapis.com/drive/v3/files";
const driveId = /^[A-Za-z0-9_-]+$/;

export const folderMime = "application/vnd.google-apps.folder";

export function driveClient({ rootFolderId, rootResourceKey, apiKey }, fetchData = fetch) {
    if (!driveId.test(rootFolderId ?? "") || !apiKey?.trim() ||
        (rootResourceKey && !driveId.test(rootResourceKey))) {
        throw new Error("The catalogue needs a public Drive folder ID and API key.");
    }

    async function request(file, params, path = "") {
        const url = new URL(filesEndpoint + path);
        for (const [name, value] of Object.entries(params)) url.searchParams.set(name, value);
        const headers = { "X-Goog-Api-Key": apiKey };
        if (file.resourceKey && driveId.test(file.resourceKey)) {
            headers["X-Goog-Drive-Resource-Keys"] = file.id + "/" + file.resourceKey;
        }
        let response;
        try {
            response = await fetchData(url, { headers, cache: "no-store", credentials: "omit",
                signal: AbortSignal.timeout(15000) });
        } catch {
            throw new Error("Google Drive could not be reached. Try again.");
        }
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            const reasons = (body.error?.errors ?? []).map(error => error.reason);
            const quota = response.status === 429 || body.error?.status === "RESOURCE_EXHAUSTED" ||
                reasons.some(reason => /quota|limit/i.test(reason));
            const error = new Error(quota ? "Google Drive is rate limiting requests. Try again later." :
                "Google Drive could not load this folder or file (HTTP " + response.status + ").");
            error.unavailable = !quota && (response.status === 404 || response.status === 410 ||
                (response.status === 403 && reasons.includes("insufficientFilePermissions")));
            throw error;
        }
        return response.json();
    }

    async function list(folder) {
        if (!driveId.test(folder.id)) throw new Error("Invalid Google Drive folder ID.");
        const files = [];
        const seen = new Set();
        let token;
        do {
            const page = await request(folder, {
                q: "'" + folder.id + "' in parents and trashed = false",
                fields: "nextPageToken,incompleteSearch,files(id,name,mimeType,size,modifiedTime,webContentLink,resourceKey,capabilities(canDownload))",
                pageSize: "1000",
                supportsAllDrives: "true",
                includeItemsFromAllDrives: "true",
                ...(token ? { pageToken: token } : {}),
            });
            if (page.incompleteSearch || (page.nextPageToken && seen.has(page.nextPageToken))) {
                throw new Error("Google Drive returned an incomplete list. Try again.");
            }
            files.push(...(page.files ?? []).filter(file =>
                driveId.test(file?.id ?? "") && typeof file.name === "string"));
            token = page.nextPageToken;
            seen.add(token);
        } while (token);
        return files;
    }

    return {
        root: { id: rootFolderId, resourceKey: rootResourceKey },
        list,
        metadata: file => request(file, { alt: "media", supportsAllDrives: "true" }, "/" + file.id),
    };
}

export function downloadLink(file) {
    if (file.capabilities?.canDownload === false || !driveId.test(file.id ?? "")) return null;

    let url;
    try {
        const candidate = new URL(file.webContentLink);
        if (candidate.protocol === "https:" && !candidate.username && !candidate.password &&
            (["drive.google.com", "drive.usercontent.google.com"].includes(candidate.hostname) ||
            candidate.hostname.endsWith(".googleusercontent.com"))) url = candidate;
    } catch {
        // Some public binary files have no webContentLink.
    }
    if (!url) {
        url = new URL("https://drive.google.com/uc");
        url.search = new URLSearchParams({ export: "download", id: file.id });
    }
    if (file.resourceKey && driveId.test(file.resourceKey) && !url.searchParams.has("resourcekey")) {
        url.searchParams.set("resourcekey", file.resourceKey);
    }
    return url.href;
}
