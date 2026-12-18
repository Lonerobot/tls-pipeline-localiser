# Test workstation data flow

How the folders in [`structure/`](.) relate, which script writes each one, and how to make a new bundle. The diagrams are Mermaid sources in [`docs/diagrams/`](../docs/diagrams), rendered to SVG with `python docs/build_diagrams.py` (needs Node.js and Chrome or Edge). Edit the `.mmd` files, not the SVGs.

`bundle_sources` is **not** unpacked from `fake_remote_repository`. It is the other way round: `bundle_sources` holds the editable source, and the remote holds the published, zipped output built from it.

## Sections

- [Data flow](data/data-flow.md)
- [What each area is](data/what-each-area-is.md)
- [Making a new bundle](data/making-a-new-bundle.md)
- [What sync does](data/what-sync-does.md)
- [Where the remote repository lives](data/where-the-remote-repository-lives.md)
- [Testing a public GitHub repository](data/testing-a-github-repository.md)
- [Studio branding and setup](data/studio-branding-and-setup.md)
- [Running something other than the selected release](data/running-other-releases.md)
- [Shared code](data/shared-code.md)
- [Installing for a user](data/installing-for-a-user.md)
- [Bundle layout](data/bundle-layout.md)
- [Environment variables](data/environment-variables.md)
