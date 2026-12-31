"""Centralized scoped validation with localized evidence reports."""
import re
from zipfile import BadZipFile, ZipFile

from .analysis import analysis_path, pending_path, source_snapshot
from .common import (DEFAULT_TARGET_LANGUAGE, LANGUAGES, ROOT, localized, normalize_target_language,
                     read_json, safe_target, translation_companion_path, validate_json)
from .documents import messages
from .localization import HAN, translation_index
from .translation import (LEGACY_PATCH_HEADER, PATCH_HEADER, TOKENS, assert_translation, patch_info, patch_path,
                          patch_progress, render_patch, reviewed_dialogue, source_strings, translated_speaker)
from .tracking import load_progress, save_validation

SCOPES = ("analysis", "translation")

STATE_ASSIGN = re.compile(r"\b(\w+)\s*=\s*__\(\s*\"([^\"\\]+)\"\s*\)")
TEXT_EMOTICON = re.compile(r"(?:[:;=8B][-^']?[)(DPpOo/\\|3]|(?<![A-Za-z0-9])[)(][-^']?[:;=])")
ASCII_PARENS = re.compile(r"\([^()]*[A-Za-z0-9\u4e00-\u9fff][^()]*\)")


def lint_translations(game, manifest, *, target_language=DEFAULT_TARGET_LANGUAGE, evidence=None, limit=10):
    """Non-blocking glossary, state-string, and Chinese punctuation hygiene warnings."""
    findings = []
    target_language = normalize_target_language(target_language)
    glossary_path = game / "context" / localized("glossary.json", target_language)
    glossary = []
    if glossary_path.is_file():
        try:
            for entry in read_json(glossary_path).get("entries", []):
                original = entry.get("original")
                exact_only = entry.get("category") == "ui"
                min_len = 2 if exact_only else 3
                if not isinstance(original, str) or len(original) < min_len:
                    continue
                flags = 0 if entry.get("caseSensitive") else re.I
                pattern = None if exact_only or not original.isascii() else re.compile(
                    rf"(?<!\w){re.escape(original)}(?!\w)", flags
                )
                expected = [original] if entry.get("preserveOriginal") else [
                    value for value in (entry.get("preferredTranslation"), *entry.get("alternatives", ()))
                    if isinstance(value, str) and value
                ]
                if expected:
                    glossary.append((original, pattern, expected, exact_only))
        except (OSError, ValueError, TypeError):
            glossary = []

    def check_pair(label, source_text, target_text):
        if len(findings) >= limit:
            return
        clean_source = TOKENS.sub("", source_text)
        clean_target = TOKENS.sub("", target_text)
        if HAN.search(target_text):
            if "..." in clean_target:
                findings.append(f"{label}: ASCII '...' found in Chinese translation; prefer '……'.")
            if len(findings) < limit and ASCII_PARENS.search(TEXT_EMOTICON.sub("", clean_target)):
                findings.append(f"{label}: ASCII '()' found in Chinese translation; prefer '（）' (keep ASCII for text emoticons).")
        for original, pattern, expected, exact_only in glossary:
            if len(findings) >= limit:
                return
            if exact_only:
                matched = clean_source.strip() == original.strip()
            else:
                matched = bool(pattern.search(clean_source)) if pattern else (original in clean_source)
            if matched and not any(term in target_text for term in expected):
                findings.append(f"{label}: glossary term '{original}' not matched (expected {' / '.join(expected[:2])}).")

    for row in manifest.get("dialogue", []):
        identity = row.get("id", "dialogue")
        for (_, src), dst in zip(row.get("original", []), row.get("translated", [])):
            check_pair(identity, src, dst)
            if len(findings) >= limit:
                return findings
    for old, new in manifest.get("strings", {}).items():
        check_pair("string", old, new)
        if len(findings) >= limit:
            return findings
    if evidence and manifest.get("strings"):
        translated_strings = {old: new for old, new in manifest["strings"].items() if new != old}
        if translated_strings:
            texts = []
            assigned = {}
            for name in evidence.get("scripts", {}):
                snapshot = source_snapshot(game, name)
                if not snapshot.is_file():
                    continue
                text = snapshot.read_text(encoding="utf-8", errors="ignore")
                texts.append(text)
                for match in STATE_ASSIGN.finditer(text):
                    var, value = match.groups()
                    if value in translated_strings:
                        assigned.setdefault(value, set()).add(var)
            if assigned:
                combined = "\n".join(texts)
                for value, vars_ in sorted(assigned.items()):
                    for var in sorted(vars_):
                        if len(findings) >= limit:
                            return findings
                        if re.search(rf"\b{re.escape(var)}\s*[!=]=\s*\"{re.escape(value)}\"", combined):
                            findings.append(
                                f"string '{value}' is assigned via {var} = __(...) and compared as state; "
                                "translating it may break game logic."
                            )
    return findings


def validate_scope(game, info, scope, language, root=ROOT, write_report=True, source_matches=True, *,
                   target_language=DEFAULT_TARGET_LANGUAGE, evidence=None):
    if scope not in SCOPES:
        raise ValueError(f"Unknown validation scope: {scope}")
    target_language = normalize_target_language(target_language)
    labels = messages(language, root)
    checked = []
    errors = []
    warnings = []
    interrupted = pending_path(game).exists()
    check = "trackingSource"
    try:
        if not source_matches:
            raise ValueError("Source inventory changed since the output was generated.")
        if interrupted:
            raise ValueError("Analysis was interrupted. Repeat the selected workflow to recover.")
        evidence = read_json(analysis_path(game)) if evidence is None else evidence
        if info["sourceFingerprint"] != evidence["sourceFingerprint"]:
            raise ValueError("Analysis source fingerprints differ.")
        checked.append({"check": check, "result": "passed"})
        if scope == "analysis":
            check = "trackingAnalysisArtifacts"
            validate_json("game-info", info, root)
            validate_json("script-analysis", evidence, root)
            context = game / "context"
            for variant in LANGUAGES.values():
                if variant in {"zh-CN", "zh-TW"}:
                    continue
                path = context / localized("glossary.json", variant)
                if path.is_file():
                    glossary = read_json(path)
                    validate_json("glossary", glossary, root)
                    if glossary.get("language", variant) != variant:
                        raise ValueError(f"Glossary language does not match its filename: {path.name}")
            legacy_glossary = context / "glossary.json"
            if legacy_glossary.is_file():
                validate_json("glossary", read_json(legacy_glossary), root)
            progress = load_progress(game)
            validate_json("progress", progress, root)
            if info["sourceFingerprint"] != progress["analysis"]["sourceFingerprint"]:
                raise ValueError("Analysis source fingerprints differ.")
            checked.append({"check": check, "result": "passed"})
            warnings.extend(info["limitations"])
        elif scope == "translation":
            glossary_path = game / "context" / localized("glossary.json", target_language)
            if glossary_path.is_file():
                glossary = read_json(glossary_path)
                validate_json("glossary", glossary, root)
                if glossary.get("language", target_language) != target_language:
                    raise ValueError(f"Glossary language does not match its filename: {glossary_path.name}")
            check = "trackingManifest"
            manifest = patch_info(game, target_language)
            if manifest is None:
                raise ValueError(f"No generated translation patch for {target_language}.")
            validate_json("translation-patch-manifest", manifest, root)
            if manifest.get("targetLanguage") != target_language:
                raise ValueError(f"Patch manifest targetLanguage does not match {target_language}.")
            progress = patch_progress(game, target_language)
            if manifest["sourceFingerprint"] != info["sourceFingerprint"] or progress["sourceFingerprint"] != info["sourceFingerprint"]:
                raise ValueError("Translation patch is stale.")
            checked.append({"check": check, "result": "passed"})
            check = "trackingPatch"
            target = manifest["target"]
            if not isinstance(manifest["path"], str):
                raise ValueError("Invalid managed translation patch path.")
            path = patch_path(game, target, recorded=manifest["path"])
            safe_target(path, game)
            script = path.read_text(encoding="utf-8")
            index = translation_index({str(path): script})[target]
            verified = list(reviewed_dialogue(evidence, manifest["dialogue"]))
            expected_script = render_patch(target, manifest["strings"], evidence, manifest["dialogue"],
                                           manifest.get("languageMenuLabel"))
            if script.startswith(LEGACY_PATCH_HEADER + "\n"):
                script = PATCH_HEADER + script[len(LEGACY_PATCH_HEADER):]
            if script != expected_script or not set(manifest["strings"]) <= source_strings(evidence):
                raise ValueError("Patch includes statements outside the verified source.")
            for old, new in index["strings"].items():
                assert_translation(old, new, allow_fragment_closes=True)
            actual_dialogue = {identity: block["translated"] for identity, block in index["dialogue"].items()}
            expected = {identity: [[translated_speaker(item["speaker"], manifest["strings"]), text, None]
                                   for item, text in statements]
                        for identity, statements in verified}
            if index["conflicts"] or index["strings"] != manifest["strings"] or actual_dialogue != expected:
                raise ValueError("Patch differs from manifest content or contains conflicting entries.")
            zip_rel = manifest.get("zipPath")
            if not zip_rel:
                for companion in manifest.get("companions", []):
                    if not translation_companion_path(path, companion, game).is_file():
                        raise ValueError(f"Missing translation companion file: {companion}")
            checked.append({"check": check, "result": "passed"})
            if zip_rel:
                check = "trackingPackage"
                zip_file = safe_target(game / zip_rel, game)
                if not zip_file.is_file():
                    raise ValueError(f"Missing packaged translation ZIP: {zip_rel}")
                try:
                    with ZipFile(zip_file) as archive:
                        names = set(archive.namelist())
                        if archive.testzip() is not None:
                            raise ValueError("Translation ZIP package has damaged contents.")
                        member = f"game/tl/{target}/{path.name}"
                        if "README.md" not in names or member not in names:
                            raise ValueError("Translation ZIP package is missing README.md or patch script.")
                        packaged_script = archive.read(member).decode("utf-8")
                        if packaged_script.startswith(LEGACY_PATCH_HEADER + "\n"):
                            packaged_script = PATCH_HEADER + packaged_script[len(LEGACY_PATCH_HEADER):]
                        if packaged_script != expected_script:
                            raise ValueError("Translation ZIP package contains a different patch script.")
                        for companion in manifest.get("companions", []):
                            member = f"game/tl/{target}/{companion}"
                            companion_path = translation_companion_path(path, companion, game)
                            if member not in names or not companion_path.is_file():
                                raise ValueError(f"Missing translation companion file: {companion}")
                            if archive.read(member) != companion_path.read_bytes():
                                raise ValueError(f"Packaged translation companion differs: {companion}")
                except BadZipFile as error:
                    raise ValueError(f"Invalid translation ZIP package: {error}") from error
                checked.append({"check": check, "result": "passed"})
            if manifest["status"] != "completed":
                warnings.append(labels["partialLocalization"])
            warnings.extend(lint_translations(game, manifest, target_language=target_language, evidence=evidence))
            checked.append({"check": "trackingCoverage", "result": "warning" if warnings else "passed"})
    except (OSError, ValueError, TypeError, KeyError) as error:
        errors.append(str(error))
        checked.append({"check": check, "result": "failed"})
    status = "FAIL" if errors else "WARNING" if warnings else "PASS"
    result = {"scope": scope, "status": status, "errors": errors, "warnings": warnings}
    if scope == "translation":
        result["targetLanguage"] = target_language
    if write_report:
        save_validation(game, info, scope, result, root, target=target_language, checks=checked,
                        status="stale" if not source_matches or interrupted else None)
    return result
