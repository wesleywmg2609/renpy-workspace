# Game Processing Report

Game: {{GAME_TITLE}}
Version: {{GAME_VERSION}}
Date: {{DATE}}
Overall status: {{PROCESSING_STATUS}}

## Pipeline Summary

| Stage | Status | Validation | Notes |
|---|---|---|---|
{{STAGE_ROWS}}

## Existing Localization

| Field | Result |
|---|---|
| Chinese localization | {{CHINESE_DETECTED}} |
| Chinese variant | {{CHINESE_VARIANT}} |
| Localization coverage | {{LOCALIZATION_COVERAGE}} |
| Version compatibility | {{LOCALIZATION_COMPATIBILITY}} |
| Translation required | {{TRANSLATION_REQUIRED}} |
| Translation action | {{TRANSLATION_ACTION}} |
| Decision reason | {{DECISION_REASON}} |
| Walkthrough translation source | {{TRANSLATION_SOURCE}} |
| Localization verification | {{LOCALIZATION_VERIFICATION}} |

## Coverage

| Component | Coverage | Status |
|---|---|---|
| Analysis | {{ANALYSIS_COVERAGE}} | {{ANALYSIS_STATUS}} |
| Translation | {{TRANSLATION_COVERAGE}} | {{TRANSLATION_STATUS}} |
| Walkthrough | {{WALKTHROUGH_COVERAGE}} | {{WALKTHROUGH_STATUS}} |

## Reused Work

{{REUSED_WORK}}

## Completed Work

{{COMPLETED_WORK}}

## Skipped Work

{{SKIPPED_WORK}}

## Failed or Blocked Work

{{BLOCKED_WORK}}

## Generated Outputs

| Output | Location |
|---|---|
{{OUTPUT_ROWS}}

When the workflow backs up an output, it saves a timestamped snapshot and `manifest.json` under `backups/`.

## Validation Summary

{{VALIDATION_SUMMARY}}

## Known Limitations

{{LIMITATIONS}}

## Unresolved Issues

{{UNRESOLVED_ISSUES}}

## Recommended Next Actions

{{NEXT_ACTIONS}}
