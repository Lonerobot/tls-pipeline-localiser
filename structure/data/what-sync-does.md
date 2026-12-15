## What sync does

<!-- ![Sync sequence: resolve, install, select](../../docs/diagrams/sync-sequence.svg) -->

<img src="../../docs/diagrams/sync-sequence.svg" alt="Sync sequence: resolve, install, select" width="700">


Version resolution prefers the override variable, then the studio `config.json` on the remote, then the last-known-good copy kept locally for offline use. An already-installed release is reused without touching the network or hashing the zip.

