# GitHub Marketplace Listing & Eligibility Report (WATT-OSC v2.3.0)

## 1. Eligibility & Qualification Audit
- **Qualification:** Qualifies as a **GitHub Action** (`action.yml` composite action at repository root) and an **Open-Source Developer Tool** (MIT License, Python 3.10+ zero-dependency package).
- **`action.yml` Compliance Check:**
  - `name`: `"watt-osc Power Oscillation Linter"` (33 chars — valid)
  - `description`: `"Audit AI data center power traces for 0.1-20 Hz grid oscillations, dP/dt spikes, BESS sizing, and NERC Level 3 risk."` (116 chars — strictly under GitHub's 125-char limit)
  - `branding`: `icon: "activity"`, `color: "yellow"` (valid Feather icon & Marketplace color)
  - `runs.using`: `"composite"` with zero external runtime dependencies
  - `permissions`: Read-only (`contents: read` in CI)
- **Version Preservation Note:** Because this project keeps version **`2.3.0`** unchanged, you can publish directly from the existing **`v2.3.0`** GitHub Release (once you push the `v2.3.0` tag and click **Releases → Draft a new release → Choose tag `v2.3.0` → Publish this Action to the GitHub Marketplace**). No new version bump is required!

## 2. Ready-to-Paste Marketplace Copy
- **Product Name:** `watt-osc Power Oscillation Linter`
- **Primary Category:** `Code quality` (Secondary: `Monitoring` or `Continuous integration`)
- **Short Description (116 chars):**
  `Audit AI data center power traces for 0.1-20 Hz grid oscillations, dP/dt spikes, BESS sizing, and NERC Level 3 risk.`
- **Long Description:**
  **WATT-OSC** (`v2.3.0`) is a zero-dependency Python 3.10+ engineering platform and GitHub Action for auditing sub-second (`0.01–20 Hz`) AI data center power oscillations, computing constrained GPU workload phase-desynchronization schedules, sizing physically constrained single- and hybrid-chemistry BESS/supercapacitor systems, and emitting SARIF 2.1.0 security/CI reports.
- **Branding Assets:**
  - Logo: `assets/watt-osc-logo.png`
  - Feature Card / Social Preview: `assets/watt-osc-social-preview.png`
  - Technical Demo Chart: `assets/watt-osc-demo-waveform.png`
- **Status:** Listing package is **READY**; live publication requires account-owner (`@metopq`) confirmation in the GitHub Releases UI.
