# Submitting to the default HACS store

This is a prep note for the repository owner. **Do not open the pull request until the checklist below is green.** Listing in the official Home Assistant integrations catalog (a PR to `home-assistant/core`) is tabled for now.

People can already install this integration in HACS as a **custom repository** (`crazyp83/ool-reverse-engineering`, category Integration). Default-store listing means it shows up in HACS without that extra step.

## Checklist

| Requirement | Status (as of 2026-12-07) |
|-------------|---------------------------|
| Public GitHub repository | Done |
| Repository description | Done |
| GitHub topics | **Not set** — the API still returns an empty topic list. Add these in the repo's About box (the gear next to About): `home-assistant`, `homekit`, `reverse-engineering`, `gemmy`, `orchestra-of-lights`, `christmas-lights`, `esp32`, `iot`, `smart-home`, `hacs`. The HACS bot will reject a default-store PR without topics. |
| Issues enabled | Done |
| OSI license (MIT) | Done |
| `hacs.json` with a `name` | Done (`Orchestra of Lights (unofficial)`) |
| `custom_components/ool/manifest.json` (`domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version`) | Done |
| Brand images in `custom_components/ool/brand/` (`icon.png` and variants) | Done |
| README (`render_readme` is on in `hacs.json`) | Done |
| Validate workflow (hassfest + `hacs/action`, no ignored checks) | **hassfest passed; hacs failed** on [run 85](https://github.com/crazyp83/ool-reverse-engineering/actions/runs/47898392717) (commit `555443c`, 2:06 PM ET, 2026-12-07). The only error is: `The repository has no valid topics`. All other hacs checks passed (license, README, issues, brands, archived, manifest, description, `hacs.json`). There is a non-blocking warning that the integration manifest has no `categories` (optional; see the Home Assistant categories docs). After you add topics, re-run Validate (Actions → Validate → Run workflow, or push any commit) and both jobs must be green before you submit. |
| A full GitHub release (not just a tag) | A `v0.6.0` release exists, but the code on `main` is **0.7.2**. After validation is green, publish **v0.7.2** with Actions → Release → Run workflow (or `gh release create`). HACS installs from the latest release, so users would otherwise get 0.6.0. |
| You are the owner (or a major contributor) | Done (`crazyp83`) |

### Donation link (pending)

A GitHub sponsorship / donation link is not set up yet. When you have picked a platform and handle (GitHub Sponsors, PayPal, Buy Me a Coffee, Ko-fi, or similar), add `.github/FUNDING.yml` and do not create that file until then. [GitHub's FUNDING.yml format](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository) lists the supported keys.

## After validation passes, publish 0.7.2, then open the PR

1. Confirm the latest **Validate** run on `main` shows **success** for both the `hassfest` job and the `hacs` job, with no ignored checks. Keep a link to that run.
2. Set the GitHub topics listed above, if they are still missing.
3. Publish the **v0.7.2** GitHub release (Actions → Release → Run workflow). Keep a link to that release.
4. Fork [hacs/default](https://github.com/hacs/default) to your account.
5. In your fork, create a **new branch from `master`**. Do not commit on `master`.
6. Edit the `integration` file (a JSON list of `"owner/repo"` strings). Add this line **alphabetically**, not at the end. As of December 2026 the neighbors are:

   ```json
     "Crazy-Duck/home-assistant-fiftyfive",
     "crazyp83/ool-reverse-engineering",
     "CreasolTech/home-assistant-creasol-dombus",
   ```

7. Open a pull request **from your personal account** (not an organization), against `hacs/default`'s `master` branch, and leave the PR editable.
8. Fill in the pull request template completely: the checklist, a link to the **v0.7.2** release, a link to a passing **HACS action** run with no `ignore`, and a link to a passing **hassfest** run. Incomplete templates are closed without comment.

The HACS bot runs its own checks on the PR (description, topics, issues, license, `hacs.json`, manifest, brands, releases, and that you own the repo). Minor problems may be marked draft; major ones close the PR.

Official instructions: [Include default repositories](https://www.hacs.xyz/docs/publish/include/).

Topics were added in the GitHub About box on 2026-12-07 so Validate could be re-run.

CI re-trigger after GitHub Actions outage (2026-12-07).
