## Testing a public GitHub repository over HTTPS

This guide describes a small public test using the current client. It distinguishes a **pipeline release** (a manifest and bundle zip) from a **GitHub Release** (a GitHub feature with downloadable assets).

### What works today

| Question | Current behavior |
|---|---|
| Can a public GitHub repository serve the pipeline? | Yes, as a tree of ordinary tracked files fetched from `raw.githubusercontent.com`. Use a branch or tag containing the required files. Individual raw-file access has been checked against GitHub; a complete sync against a dedicated GitHub test repository has not yet been verified. |
| Can I use GitHub Release assets instead? | Not directly. The client requests paths under one static base URL; GitHub Release assets use a different URL layout. In a live check, a public asset also redirected to an HTTPS URL with a query string, which the current redirect policy rejected. |
| Does the studio `config.json` go at the repository root? | It goes at the **configured HTTPS base**, alongside the `hosts` folder. This is the Git repository root if the base ends at the branch name. A subfolder also works if the URL points to that subfolder and the complete expected tree is beneath it. |
| Must the Git repository contain only releases and `config.json`? | No. It needs the files shown below, but may also contain a README or other non-sensitive files. Application source folders are not required: the client downloads the published zips. |

The client treats HTTPS as read-only. Publishing bundles, selecting studio releases and updating the files on GitHub are maintainer tasks; the tray cannot write to a web repository.

The HTTPS reader and redirect rules are in [`repository.py`](../../src/localiser/repository.py); fetching and verifying a release is in [`install.py`](../../src/localiser/install.py). [`publisher.py`](../../src/localiser/publisher.py) generates the files, while [`studio.py`](../../src/localiser/studio.py) only edits folder repositories. Release discovery and web branding are implemented in [`clone.py`](../../src/localiser/clone.py) and [`branding.py`](../../src/localiser/branding.py).

### Required files

For a base URL at the Git repository root, commit this tree to the branch being tested:

```text
config.json
hosts/
  maya/
    1.0.0/
      manifest.json
      pipeline.zip
```

For every selected host and bundle version, the client requests `hosts/<host>/<bundle-version>/manifest.json`, followed by the artifact named in that manifest. The publisher normally names it `pipeline.zip`. The manifest identifies the host and release, the entry-point folder and the zip's SHA-256; generate it with the publisher rather than writing it by hand. Keep each published host/version immutable.

The **studio** `config.json` at the HTTPS base selects bundle versions for DCC versions:

```json
{
    "schema_version": 1,
    "studio": "Test",
    "hosts": {
        "maya": {
            "2026": {
                "bundle_version": "1.0.0"
            }
        }
    }
}
```

An empty `"hosts": {}` is valid but selects no applications. A listed application version with `"bundle_version": null` explicitly selects no bundle. The manifest's release ID must match the studio selection and the folder name.

This file is **not** the machine's local pipeline-root `config.json`. The local file instead contains `remote_repository`, optional enabled host versions and the local bundle-storage location. Do not copy it over the studio config.

### Create a test depot

1. Create a separate **public** GitHub repository, initialized with a README and a `main` branch. Clone it to an empty local folder. Public repository files, release assets and their history are visible to everyone: inspect all files, including bundle contents and shared packages, and never publish credentials, private studio data or proprietary tools.
2. From the localiser checkout, publish a small, approved test source to that clone. For example, replace the depot path with your clone:

   ```powershell
   $depot = "C:\work\pipeline-depot"
   $env:PYTHONPATH = "src"
   .\.venv\Scripts\python.exe -m localiser publish structure\bundle_sources\maya\1.0.0 maya 1.0.0 --shared structure\shared_sources --remote $depot
   ```

   This creates the manifest and zip in `$depot\hosts\maya\1.0.0`. `--remote` is a local folder, not the GitHub HTTPS URL. Use your own approved test source if the example or shared packages are not suitable for public distribution.
3. Add the studio `config.json` shown above to `$depot`, next to `hosts`. Check the generated manifest, inspect the zip and review the files to be published. Commit and push `config.json` and `hosts` to the branch. Do not overwrite an existing published bundle version; use a new version instead.
4. Configure the tray's **Studio pipeline repository** field with the raw **base URL**, replacing the owner, repository and branch:

   ```text
   https://raw.githubusercontent.com/OWNER/REPOSITORY/main
   ```

   Do not use the GitHub repository's HTML page, a `blob` URL, or the URL of `config.json` itself. For a depot in a subfolder, append that subfolder to the base URL. Confirm that adding `/config.json` and the manifest and zip paths to the base returns the actual files.

GitHub blocks ordinary Git files larger than 100 MiB, warns above 50 MiB, and limits browser uploads to 25 MiB. Git is not ideal for accumulating large binary releases. Git LFS and its redirects are not covered by the current end-to-end tests, so do not assume an LFS-hosted zip works with this client. See [GitHub's file-size limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

### Test without disturbing an existing installation

Use a separate pipeline root **and** bundle store. Bundles and the last-known studio config are not scoped by remote repository, so pointing an existing store at a different repository with the same host/version can reuse old content. Do not remove or overwrite your existing configuration or bundles.

For a CLI test, create a new empty local pipeline folder and place this **local** `config.json` inside it, replacing the URL. Its relative `bundle_repository` keeps downloaded files under that test folder:

```json
{
    "schema_version": 1,
    "remote_repository": "https://raw.githubusercontent.com/OWNER/REPOSITORY/main",
    "bundle_repository": "./bundles",
    "hosts": {
        "maya": ["2026"]
    }
}
```

From the localiser checkout, substitute that folder's path:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m localiser --pipeline "C:\work\pipeline-https-test" sync maya 2026
```

`TLS_PIPELINE_REPOSITORY`, if set in the process environment, overrides the local URL; a `TLS_PIPELINE_MAYA_BUNDLE` pin also overrides the studio selection. Use a separate test environment without those overrides unless deliberately testing them. A successful sync fetches the studio config and manifest, checks the manifest identity and artifact checksum, safely extracts the zip and selects the completed bundle. DCC startup uses that prepared local selection and does not download at startup.

To test an update, publish a **new** bundle version, push its manifest and zip, then update and push the studio selection. Sync again. Test rollback by selecting a retained older version, and test offline startup only after a successful sync. Keep the test store isolated: the client reuses already completed bundles rather than downloading a changed zip with the same version.

### Limitations and future work

- **GitHub Release assets:** Direct support needs a GitHub-specific mapping from host/version to release tag and assets, plus a secure policy for GitHub's HTTPS asset redirects with query strings. The current general HTTPS policy rejects query strings on redirects. Merely attaching `manifest.json` and `pipeline.zip` to a GitHub Release does not make them appear under the required static paths. A static HTTPS mirror is an alternative today. GitHub's automatically generated source archives are not the publisher's bundle.
- **Publishing and selection:** The tray and CLI do not upload to GitHub or edit a web-hosted studio config. Maintainers must publish to a local staging folder and deploy files and selection changes separately. Publish and verify the complete bundle before selecting it; retain prior versions for rollback.
- **Discovery and branding:** HTTPS cannot list all release folders. The Create page can offer installed releases and those selected in the studio config, but not every unselected remote release. The studio name is read over HTTPS; the studio logo is currently not loaded from a web repository.
- **Access and trust:** The client has no GitHub authentication support; this guide covers public files only. HTTPS is required except for loopback tests, configured URLs cannot contain credentials, query strings or fragments, and config and manifest files are limited to 1 MiB. The manifest checksum detects corruption, but an attacker who can replace both manifest and zip can supply matching executable code. Restrict publishing rights and consider signed releases or another independent trust mechanism before relying on public delivery.
- **Operational verification:** The 15 tests in [`test_repository.py`](../../tests/test_repository.py) cover a loopback HTTP server, including sync, checksums and offline behavior. On 18 December 2026, the live checks above exercised a public raw file and a Release-asset redirect, not a complete GitHub sync, update, rollback or offline launch. Test those end to end using a dedicated public depot before production use.

For a more detailed proposed direct GitHub backend and the static-mirror workflow, see [where the remote repository lives](where-the-remote-repository-lives.md). GitHub documents [Release assets and their limits](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) separately from ordinary Git files.
