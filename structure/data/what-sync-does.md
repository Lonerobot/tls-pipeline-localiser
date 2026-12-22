## What sync does

<!-- ![Sync sequence: resolve, install, select](../../docs/diagrams/sync-sequence.svg) -->

<img src="../../docs/diagrams/sync-sequence.svg" alt="Sync sequence: resolve, install, select" width="700">


Version resolution prefers the override variable, then the studio `config.json` on the remote, then the last-known-good copy kept locally for offline use. An already-installed release is reused without touching the network or hashing the zip.

TVPaint sync additionally reconciles a per-profile file manifest with the selected release. It copies
new or changed files, removes previously managed files absent from the bundle, and retains unrelated
files; a failed deployment can leave partial changes. See the [TVPaint blueprint](../../src/localiser_tray/blueprints/tvpaint/README.md)
for migration, collision and recovery details.

