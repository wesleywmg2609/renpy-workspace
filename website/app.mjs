import { config } from "./config.mjs";
import { driveClient } from "./drive.mjs";
import { filterCatalogue, loadCatalogue } from "./catalogue.mjs";

const search = document.querySelector("#search");
const language = document.querySelector("#language");
const status = document.querySelector("#status");
const results = document.querySelector("#games");
const refresh = document.querySelector("#refresh");
const theme = document.querySelector("#theme-toggle");
let catalogue = { games: [], skippedFolders: 0 };

function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
}

function link(text, href) {
    const node = element("a", text);
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";
    return node;
}

function describePatch(patch) {
    const details = [];
    const bytes = Number(patch.size);
    if (patch.size !== undefined && Number.isFinite(bytes) && bytes >= 0) {
        const units = ["B", "KiB", "MiB", "GiB", "TiB"];
        const unit = Math.min(units.length - 1, Math.floor(Math.log(Math.max(bytes, 1)) / Math.log(1024)));
        const size = new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(bytes / 1024 ** unit);
        details.push(size + " " + units[unit]);
    }
    const date = new Date(patch.modifiedTime);
    if (patch.modifiedTime && !Number.isNaN(date.valueOf())) {
        details.push("Updated " + new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" }).format(date));
    }
    return details.join(" · ");
}

function renderGame(game) {
    const card = element("article", null, "game-card");
    const heading = element("header", null, "game-heading");
    if (game.coverImage) {
        const cover = element("img");
        cover.alt = "";
        cover.loading = "lazy";
        cover.referrerPolicy = "no-referrer";
        cover.addEventListener("error", () => cover.remove(), { once: true });
        cover.src = game.coverImage;
        heading.append(cover);
    }
    const about = element("div");
    about.append(element("h2", game.name));
    if (game.description) about.append(element("p", game.description));
    if (game.officialUrl) about.append(link("Official game page", game.officialUrl));
    heading.append(about);
    card.append(heading);
    if (game.installation) {
        const instructions = element("details", null, "installation");
        instructions.append(element("summary", "Installation instructions"), element("p", game.installation));
        card.append(instructions);
    }
    for (const release of game.releases) {
        const section = element("section", null, "release");
        const items = element("ul", null, "patch-list");
        for (const patch of release.patches) {
            const row = element("li", null, "patch");
            const wording = element("div");
            wording.append(element("div", patch.label + " (" + patch.language + ")"),
                element("div", describePatch(patch), "patch-details"));
            const download = patch.download ? link("Download ZIP", patch.download) : element("span", "Unavailable");
            if (patch.download) {
                download.className = "download";
                download.setAttribute("aria-label", "Download " + game.name + " " + release.version + " " + patch.label + " ZIP");
            }
            row.append(wording, download);
            items.append(row);
        }
        section.append(element("h3", release.version), items);
        card.append(section);
    }
    return card;
}

function render() {
    const visible = filterCatalogue(catalogue.games, search.value, language.value);
    results.replaceChildren(...visible.map(renderGame));
    const summary = visible.length ? visible.length + (visible.length === 1 ? " game" : " games") :
        catalogue.games.length ? "No games match these filters." : "No translation patches are available.";
    status.textContent = summary + (catalogue.skippedFolders ? " Some Drive folders are unavailable." : "");
}

async function refreshCatalogue() {
    refresh.disabled = search.disabled = language.disabled = true;
    results.setAttribute("aria-busy", "true");
    status.textContent = "Loading patches…";
    try {
        catalogue = await loadCatalogue(driveClient(config));
        const selected = language.value;
        const labels = new Map();
        for (const game of catalogue.games) {
            for (const release of game.releases) {
                for (const patch of release.patches) labels.set(patch.language, patch.label);
            }
        }
        language.replaceChildren(new Option("All languages", ""));
        for (const [code, label] of [...labels].sort((a, b) => a[1].localeCompare(b[1]))) {
            language.add(new Option(label + " (" + code + ")", code));
        }
        language.value = labels.has(selected) ? selected : "";
        search.disabled = language.disabled = !catalogue.games.length;
        render();
    } catch (error) {
        search.disabled = language.disabled = !catalogue.games.length;
        status.textContent = error.message + (catalogue.games.length ? " Showing the previous results." : "");
    } finally {
        results.setAttribute("aria-busy", "false");
        refresh.disabled = false;
    }
}

function applyTheme(light) {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    theme.setAttribute("aria-pressed", String(light));
    theme.textContent = light ? "Dark mode" : "Light mode";
}

try {
    applyTheme(localStorage.getItem("patch-catalogue-theme") === "light");
} catch {
    applyTheme(false);
}
theme.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme !== "light";
    applyTheme(next);
    try {
        localStorage.setItem("patch-catalogue-theme", next ? "light" : "dark");
    } catch {
        // The session still supports theme switching when storage is disabled.
    }
});
search.addEventListener("input", render);
language.addEventListener("change", render);
refresh.addEventListener("click", refreshCatalogue);
refreshCatalogue();
