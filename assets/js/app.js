(() => {
    "use strict";
    const get = (id) => document.getElementById(id);
    const embedded = (id) => JSON.parse(get(id).textContent);
    const node = (tag, text, className) => {
        const element = document.createElement(tag);
        if (text != null) element.textContent = text;
        if (className) element.className = className;
        return element;
    };

    function evaluate(rule, variables) {
        if (!rule || rule.type === "always") return true;
        const value = (key) => evaluate(rule[key], variables);
        if (rule.type === "literal") return rule.value;
        if (rule.type === "variable") return variables[rule.name];
        if (rule.type === "not") {
            const result = value("operand");
            return result === undefined ? undefined : !result;
        }
        if (rule.type === "all" || rule.type === "any") {
            const values = rule.operands.map((operand) => evaluate(operand, variables));
            if (rule.type === "all" && values.some((item) => item !== undefined && !item)) return false;
            if (rule.type === "any" && values.some(Boolean)) return true;
            return values.includes(undefined) ? undefined : rule.type === "all";
        }
        if (rule.type === "compare") {
            const left = value("left");
            const right = value("right");
            if (left === undefined || right === undefined) return undefined;
            if (rule.operator === "eq") return left === right;
            if (rule.operator === "ne") return left !== right;
            if (typeof left !== typeof right) return undefined;
            if (rule.operator === "lt") return left < right;
            if (rule.operator === "le") return left <= right;
            if (rule.operator === "gt") return left > right;
            if (rule.operator === "ge") return left >= right;
        }
        return undefined;
    }

    function start(data, labels) {
        const { game, chapters, routes, metadata, achievements } = data;
        if (data.schemaVersion !== "1.0.0" || !game?.id || !Array.isArray(chapters) || !Array.isArray(routes)) {
            throw new Error("Unsupported walkthrough format.");
        }
        const t = (key) => labels[key] || key;
        const choices = chapters.flatMap((chapter) => chapter.choices).sort((a, b) => a.sequence - b.sequence);
        const choiceMap = new Map(choices.map((choice) => [choice.id, choice]));
        const storageKey = JSON.stringify(["visual-novel-walkthrough", game.id, game.version]);
        const emptyProgress = () => ({
            schemaVersion: "1.0.0", gameId: game.id, gameVersion: game.version,
            selectedRouteId: null, completedChoices: [], selectedOptions: {},
            completedChapters: [], preferences: { theme: "dark", spoilerFree: true }, lastUpdated: null,
        });
        const container = get("walkthrough-content");
        const chapterFilter = get("chapter-filter");
        const routeFilter = get("route-filter");
        const search = get("search-input");
        const spoiler = get("spoiler-toggle");
        const fileInput = get("progress-file");
        const theme = get("theme-toggle");
        const revealed = new Set();
        const expanded = new Set();
        let progress = emptyProgress();
        let storageAvailable = true;

        function notice(message) {
            const status = get("notice");
            status.textContent = t(message);
            status.hidden = !message;
        }

        function importProgress(value) {
            const ids = (list) => Array.isArray(list) && list.every((item) => typeof item === "string");
            if (value?.schemaVersion !== "1.0.0" || value.gameId !== game.id ||
                !(typeof value.gameVersion === "string" || value.gameVersion === null) ||
                !ids(value.completedChoices) || !ids(value.completedChapters) ||
                !value.selectedOptions || typeof value.selectedOptions !== "object" ||
                Array.isArray(value.selectedOptions) || !ids(Object.values(value.selectedOptions)) ||
                !(typeof value.selectedRouteId === "string" || value.selectedRouteId === null) ||
                !["dark", "light"].includes(value.preferences?.theme) ||
                typeof value.preferences?.spoilerFree !== "boolean") {
                throw new Error("Invalid progress.");
            }
            const completedChoices = [...new Set(value.completedChoices)].filter((id) => choiceMap.has(id));
            const selectedOptions = Object.fromEntries(Object.entries(value.selectedOptions).filter(
                ([id, option]) => choiceMap.get(id)?.options.some((item) => item.id === option)));
            const selectedRouteId = routes.some((route) => route.id === value.selectedRouteId) ? value.selectedRouteId : null;
            const removed = completedChoices.length !== value.completedChoices.length ||
                Object.keys(selectedOptions).length !== Object.keys(value.selectedOptions).length ||
                selectedRouteId !== value.selectedRouteId;
            return { removed, progress: { ...emptyProgress(), selectedOptions, completedChoices, selectedRouteId,
                preferences: { ...value.preferences } } };
        }

        try {
            const stored = localStorage.getItem(storageKey);
            if (stored) {
                const restored = importProgress(JSON.parse(stored));
                progress = restored.progress;
                if (restored.removed) notice("migrated");
            }
        } catch {
            storageAvailable = false;
            notice("storageError");
        }

        function save() {
            progress.lastUpdated = new Date().toISOString();
            if (storageAvailable) {
                try {
                    localStorage.setItem(storageKey, JSON.stringify(progress));
                    return;
                } catch {
                    storageAvailable = false;
                }
            }
            notice("storageError");
        }

        function availability() {
            const variables = Object.assign(Object.create(null), data.initialVariables);
            const results = new Map();
            for (const choice of choices) {
                const eligible = evaluate(choice.availability, variables);
                const options = new Map(choice.options.map((option) => [option.id, evaluate(option.availability, variables)]));
                results.set(choice.id, { eligible, options });
                const selected = choice.options.find((option) => progress.selectedOptions[choice.id] === option.id);
                if (!selected || !eligible || !options.get(selected.id)) continue;
                for (const effect of selected.effects) {
                    if (effect.type !== "variable-change") continue;
                    const key = effect.variable;
                    if (effect.operation === "set") variables[key] = effect.value;
                    else if (typeof variables[key] === "number" && typeof effect.value === "number") {
                        variables[key] += effect.operation === "add" ? effect.value : -effect.value;
                    } else variables[key] = undefined;
                }
            }
            return results;
        }

        function visibleWording(text) {
            const tags = /\{\{|\{#[^{}\r\n]*\}|\{\/?(?:a|alpha|b|bt|color|cps|fast|font|i|k|nw|outlinecolor|p|plain|s|sc|size|u|w)(?:=[^{}\r\n]*)?\}/gi;
            return text?.replace(tags, (tag) => tag === "{{" ? "{" : "");
        }

        function wording(parent, item) {
            const display = visibleWording(item.displayText);
            const original = visibleWording(item.original);
            if (display != null) parent.append(node("span", display, "choice-original"));
            if (original && original !== display) {
                parent.append(node("span", t("original") + " · " + original, "choice-translation"));
                if (display == null) parent.append(node("span", t("translationMissing"), "metadata choice-warning"));
            }
        }

        function recommendations(option) {
            return option.recommendations.filter((item) => !progress.selectedRouteId || item.routeId === progress.selectedRouteId);
        }

        function optionCard(choice, option, state) {
            const card = node("div", null, "option");
            const label = node("label", null, "option-label");
            const radio = node("input");
            radio.type = "radio";
            radio.name = "choice-" + choice.id;
            radio.dataset.focus = option.id;
            radio.checked = progress.selectedOptions[choice.id] === option.id;
            radio.disabled = state !== undefined && !state;
            radio.addEventListener("change", () => {
                progress.selectedOptions = { ...progress.selectedOptions, [choice.id]: option.id };
                if (!progress.completedChoices.includes(choice.id)) progress.completedChoices.push(choice.id);
                update(option.id);
            });
            const text = node("span", null, "option-wording");
            wording(text, option);
            label.append(radio, text);
            card.append(label);
            if (state === undefined) card.append(node("small", t("conditional"), "choice-warning"));
            for (const item of recommendations(option)) {
                const route = routes.find((entry) => entry.id === item.routeId);
                card.append(node("div", [route?.name, t(item.status), t(item.confidence)].filter(Boolean).join(" · "),
                    "metadata choice-recommended"));
            }
            if (!progress.preferences.spoilerFree) {
                for (const key of ["missable", "routeLocking"]) {
                    if (option.flags[key]) card.append(node("div", t(key), "metadata choice-warning"));
                }
            }
            if (option.consequences.length || option.effects.length) {
                const shown = revealed.has(option.id) || !progress.preferences.spoilerFree;
                if (progress.preferences.spoilerFree) {
                    const button = node("button", t(shown ? "hideConsequences" : "consequences"), "disclosure");
                    button.dataset.focus = "effect-" + option.id;
                    button.setAttribute("aria-expanded", String(shown));
                    button.addEventListener("click", () => {
                        if (shown) revealed.delete(option.id);
                        else revealed.add(option.id);
                        render(button.dataset.focus);
                    });
                    card.append(button);
                }
                if (shown) {
                    for (const item of option.consequences) card.append(node("p", item.text));
                    for (const effect of option.effects) {
                        const description = effect.type === "variable-change"
                            ? [effect.variable, t(effect.operation), effect.value].join(" ")
                            : t(effect.type) + " " + effect.target;
                        card.append(node("div", description, "metadata"));
                    }
                }
            }
            return card;
        }

        function choiceCard(choice, state) {
            const card = node("article", null, "choice-card");
            const top = node("div", null, "card-header");
            const checkbox = node("input");
            checkbox.type = "checkbox";
            checkbox.checked = progress.completedChoices.includes(choice.id);
            checkbox.dataset.focus = "done-" + choice.id;
            card.dataset.completed = String(checkbox.checked);
            checkbox.addEventListener("change", () => {
                if (checkbox.checked) progress.completedChoices.push(choice.id);
                else {
                    progress.completedChoices = progress.completedChoices.filter((id) => id !== choice.id);
                    delete progress.selectedOptions[choice.id];
                }
                update(checkbox.dataset.focus);
            });
            const complete = node("label", null, "complete");
            complete.append(checkbox, document.createTextNode(t("completeChoice")));
            top.append(node("span", t("choices") + " " + choice.sequence, "metadata"), complete);
            card.append(top);
            if (choice.prompt.original != null || choice.prompt.displayText != null) {
                const text = node("p", null, "option-wording");
                wording(text, choice.prompt);
                card.append(text);
            }
            if (!state.eligible || choice.analysisStatus === "partial") {
                card.append(node("p", t("conditional"), "metadata choice-warning"));
            }
            const recommended = choice.options.filter((option) => recommendations(option).some((rec) =>
                ["recommended", "required"].includes(rec.status)));
            const visible = !recommended.length || expanded.has(choice.id) || !progress.preferences.spoilerFree || search.value.trim()
                ? choice.options : choice.options.filter((option) =>
                    recommended.includes(option) || progress.selectedOptions[choice.id] === option.id);
            if (visible.length < choice.options.length) {
                const button = node("button", t("alternatives"), "disclosure");
                button.addEventListener("click", () => {
                    expanded.add(choice.id);
                    render(choice.options.find((option) => !visible.includes(option))?.id);
                });
                card.append(button);
            }
            for (const option of visible) {
                card.append(optionCard(choice, option, state.eligible ? state.options.get(option.id) : state.eligible));
            }
            return card;
        }

        function matches(choice, keyword) {
            if (progress.selectedRouteId && choice.options.some((option) => option.recommendations.length) &&
                !choice.options.some((option) => recommendations(option).length)) return false;
            if (!keyword) return true;
            const words = [choice.prompt.displayText, choice.prompt.original];
            for (const option of choice.options) {
                words.push(option.displayText, option.original);
                if (!progress.preferences.spoilerFree) words.push(...option.consequences.map((item) => item.text));
            }
            return words.some((word) => visibleWording(word)?.toLocaleLowerCase().includes(keyword));
        }

        function render(focus) {
            const states = availability();
            const eligible = (choice) => {
                const value = states.get(choice.id).eligible;
                return value === undefined || Boolean(value);
            };
            const completed = new Set(progress.completedChoices);
            const active = choices.filter(eligible);
            const done = active.filter((choice) => completed.has(choice.id)).length;
            progress.completedChapters = chapters.filter((chapter) => {
                const items = chapter.choices.filter(eligible);
                return items.length && items.every((choice) => completed.has(choice.id));
            }).map((chapter) => chapter.id);
            document.documentElement.dataset.theme = progress.preferences.theme;
            theme.setAttribute("aria-pressed", String(progress.preferences.theme === "light"));
            spoiler.checked = progress.preferences.spoilerFree;
            routeFilter.value = progress.selectedRouteId || "";
            get("selected-route").textContent = routes.find((route) => route.id === progress.selectedRouteId)?.name || t("allRoutes");
            get("completion-count").textContent = done + " / " + active.length;
            const percent = active.length ? Math.round(100 * done / active.length) : 0;
            get("progress-track").setAttribute("aria-valuenow", String(percent));
            get("progress-fill").style.width = percent + "%";
            const fragment = document.createDocumentFragment();
            if (metadata.analysisStatus === "partial") fragment.append(node("p", t("partial"), "choice-warning"));
            if (active.some((choice) => states.get(choice.id).eligible === undefined)) {
                fragment.append(node("p", t("conditionalProgress"), "metadata"));
            }
            if (choices.length) fragment.append(node("p", t("localization") + " · " + t(metadata.translationSource), "metadata"));
            const keyword = search.value.trim().toLocaleLowerCase();
            let count = 0;
            for (const chapter of chapters) {
                if (chapterFilter.value && chapterFilter.value !== chapter.id) continue;
                const items = chapter.choices.filter((choice) => matches(choice, keyword));
                if (!items.length) continue;
                const section = node("section", null, "chapter");
                const title = progress.completedChapters.includes(chapter.id) ? chapter.title + " · " + t("done") : chapter.title;
                section.append(node("h2", title));
                for (const choice of items) section.append(choiceCard(choice, states.get(choice.id)));
                fragment.append(section);
                count += items.length;
            }
            if (!count) fragment.append(node("p", t("noResults"), "panel"));
            if (!progress.preferences.spoilerFree && achievements?.length) {
                const section = node("section", null, "panel");
                section.append(node("h2", t("achievements")));
                for (const item of achievements) section.append(node("h3", item.title), node("p", item.description));
                fragment.append(section);
            }
            container.replaceChildren(fragment);
            if (focus) [...container.querySelectorAll("[data-focus]")].find((item) => item.dataset.focus === focus)?.focus();
        }

        function update(focus) {
            render(focus);
            save();
        }

        function select(control, name, entries) {
            for (const [id, label] of [["", t(name)], ...entries]) {
                const option = node("option", label);
                option.value = id;
                control.append(option);
            }
            control.disabled = !entries.length;
        }
        select(chapterFilter, "allChapters", chapters.map((chapter) => [chapter.id, chapter.title]));
        select(routeFilter, "allRoutes", routes.map((route) => [route.id, route.name]));
        chapterFilter.addEventListener("change", () => render());
        routeFilter.addEventListener("change", () => {
            progress.selectedRouteId = routeFilter.value || null;
            update();
        });
        search.addEventListener("input", () => render());
        theme.addEventListener("click", () => {
            progress.preferences.theme = progress.preferences.theme === "dark" ? "light" : "dark";
            update();
        });
        spoiler.addEventListener("change", () => {
            progress.preferences.spoilerFree = spoiler.checked;
            revealed.clear();
            update();
        });
        get("reset-progress").addEventListener("click", () => {
            if (!window.confirm(t("resetPrompt"))) return;
            progress = emptyProgress();
            revealed.clear();
            expanded.clear();
            update();
        });
        get("export-progress").addEventListener("click", () => {
            const blob = new Blob([JSON.stringify(progress, null, 2)], { type: "application/json" });
            const link = node("a");
            link.href = URL.createObjectURL(blob);
            link.download = game.id.replace(/[^a-z0-9-]/gi, "-") + ".progress." + metadata.outputLanguage.toLowerCase() + ".json";
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        });
        get("import-progress").addEventListener("click", () => fileInput.click());
        fileInput.addEventListener("change", async () => {
            const file = fileInput.files[0];
            if (!file) return;
            try {
                if (file.size > 8 * 1024 * 1024) throw new Error("Progress file too large.");
                const value = JSON.parse(await file.text());
                const imported = importProgress(value);
                if ((imported.removed || value.gameVersion !== game.version) && !window.confirm(t("importPrompt"))) return;
                progress = imported.progress;
                update();
                if (storageAvailable) notice(imported.removed ? "migrated" : "imported");
            } catch {
                notice("importError");
            } finally {
                fileInput.value = "";
            }
        });
        render();
    }

    let labels;
    try {
        labels = embedded("walkthrough-labels");
        start(embedded("walkthrough-data"), labels);
    } catch (error) {
        console.error(error);
        get("walkthrough-content").textContent = labels?.loadError || "Unable to load this walkthrough.";
    }
})();
