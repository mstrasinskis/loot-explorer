# Security

## Supported versions

Only the latest release gets fixes, security fixes included ([ADR-0035](docs/adr/0035-releases-and-versions.md)). A fix comes out as a new release, never as a change to one already published, so the way to take it is to upgrade. The [changelog](CHANGELOG.md) says what each release changes, under *Security* for a fix of this kind, and *Version* at the end of Settings names the version that an instance runs.

## Reporting a vulnerability

Report a vulnerability privately, through GitHub: on the repository's page, open the *Security* tab and choose *Report a vulnerability*. Please do not open a public issue for it.

Say what an attacker can do and how, with the version from Settings, the steps that show it, and what you expected instead. A report that comes with a fix is welcome, as a patch in the report rather than a public pull request. The project is kept by one person in their own time: a reply may take some days, and there is no bounty.

## What the app protects, and what it does not

[docs/security-review.md](docs/security-review.md) is the review of the whole app: its trust boundaries, the findings fixed and the ones still open, the properties verified with their tests, and the assumptions that nothing verified. A report of a finding it already lists as open is still welcome when it shows a way to exploit it that the review missed.

Loot Explorer is for personal use: an instance holds your own catalog and those of the people you live with, and is not a service for other people. Whoever runs an instance holds its data directory, which keeps the catalogs in the clear, and can read every catalog on it, as can whoever gets a copy of the directory ([ADR-0039](docs/adr/0039-no-encryption-at-rest.md)): that is how the app is designed, not a vulnerability. The disk's encryption and an encrypting backup tool protect the directory and its copies ([install.md](docs/install.md#keep-the-data-safe)).
