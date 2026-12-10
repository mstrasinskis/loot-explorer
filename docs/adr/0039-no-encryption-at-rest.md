# ADR-0039: The content is stored in the clear, and the disk and the backups protect it

**Status:** Accepted · 2026-12-10

It supersedes [ADR-0028](0028-encryption-at-rest.md), and the instance key with the account keys that it wraps in [ADR-0034](0034-password-accounts-and-an-instance-key.md), whose accounts, passwords and sign-ins stand. It revises what [ADR-0033](0033-one-image-with-sqlite.md) says of the data directory and of the settings that an instance requires. The [simplification review](../simplification-review.md) weighed it before the first public release.

## Context

- **What ADR-0028 and ADR-0034 built.** Each account has a key of 256 random bits, which seals its content with AES-256-GCM: the items with their functions and vectors, the notes, the verdicts of the search for replaceable things, the Before you buy sessions, the conversation, the thumbnails and the photos. The database holds that key only in `accounts.wrapped_key`, sealed by a key derived from the instance key, `ENCRYPTION_KEY`, a required setting. `ENCRYPTION_KEY_PREVIOUS` wraps every account key again under a new one at the next start.
- **What the seal protects:** a copy of the data directory taken without the instance key, such as a backup, a host's snapshot or a disk that changes hands. `compose.yaml` keeps `.env`, which holds the key, beside `data/`, so a copy of the instance's directory takes both, and a host in the cloud keeps the key in its settings beside the volume. The guides ask the person who runs the instance to keep the two apart, and nothing checks that they do.
- **What it does not protect against:** whoever runs the instance holds the key and the data, and reads every catalog on it ([ADR-0034](0034-password-accounts-and-an-instance-key.md)). The app is for personal use, so that person is the owner of the catalogs or someone close to them. A host that keeps both reads them too, and a compromised server sees what its requests open.
- **What other tools give.** The disk's encryption, such as FileVault, BitLocker or LUKS, closes a disk that changes hands. An encrypting backup tool, such as restic or borg, closes the copies, under a key that the backup keeps apart from the data by its design. Together they protect what the seal protects, and they are what people who host their own apps already use.
- **What the seal costs:**
  - **A key through the code:** a parameter through the routes, the catalog, the search, the background tasks, the tools and the agents.
  - **The queries in Python:** the filters, the order and the sums of the catalog, and every search over the content, run in Python and numpy, because the database cannot read a sealed field.
  - **The start and the settings:** a required setting whose loss loses every catalog, the check of the key at each start, and the rewrap under a new key.
  - **The size:** about 1,250 lines with the tests.
- **Why now.** Once a release is public, removing the seal is a data migration, and the project makes none ([backlog](../backlog.md#data-that-no-longer-fits-the-model)). No published release has had the instance key: 0.1.0 sealed the content under the token.
- **The alternatives weighed:**
  - **Keep the seal,** with the guides' rule of keeping `.env` apart from the backups: it protects a copy only where the person who runs the instance keeps to that rule, at the cost above.
  - **The whole database file encrypted,** with SQLCipher: a native build of SQLite, the photos sealed apart, and the key in the same place, as [ADR-0034](0034-password-accounts-and-an-instance-key.md) found.
  - **The key in the data directory,** made by the first start: one required setting fewer, and the key in every copy, which closes none of them.

## Decision

- **The content is stored in the clear in `DATA_DIR`.** The same tables hold the same content. Texts are TEXT columns, the item's payload, the verdicts, the Before you buy session's thing and messages and the assistant's answers are JSON, and the thumbnails and the vectors are bytes. The photos are plain image files in `photos/`, as they were uploaded.
- **The vectors keep their format:** 8-bit integers with the hash of their text, a quarter of the provider's floats. That is a choice of size, not of the seal.
- **No key of the app protects the data directory.** Protecting it and its backups is the job of the disk's encryption and of an encrypting backup tool, such as restic or borg, which [install.md](../install.md) and [running.md](../running.md#backup-and-restore) recommend.
- **The credentials stay as they are,** as [ADR-0034](0034-password-accounts-and-an-instance-key.md) has them: the passwords as Argon2id hashes, the sign-ins' secrets as their SHA-256, and the passkeys as their public keys.
- **The key goes with all its parts:** `ENCRYPTION_KEY` and `ENCRYPTION_KEY_PREVIOUS`, the start's check of the key, the rewrap, `accounts.wrapped_key`, the account keys and `app/crypto.py`. `OPENROUTER_API_KEY` is the one required setting.
- **The export stays as it is,** with the same archive and the same version of its format. It is the way a catalog leaves the instance, and the way into this version from an earlier one.
- **No data is migrated.** One schema migration drops `accounts.wrapped_key` and changes the types of the sealed columns, on an empty database. On a database that holds an account it refuses to run, and the start stops with a message that says what to do: export each catalog with the version before, empty the data directory, start this version and import the archives.

## Consequences

- **Whoever holds the data directory, or a copy of it, reads every catalog on it:** the items, the notes, the verdicts, the sessions, the conversation, the thumbnails and the photos. Before, that took the directory and `.env` together, which the person who runs the instance holds anyway.
- **A backup holds the catalogs in the clear.** The guides say so, and recommend an encrypting backup tool and the disk's encryption.
- **No key can be lost:** a copy of the directory restores without one, and a lost `.env` loses no catalog.
- **`ENCRYPTION_KEY` and `ENCRYPTION_KEY_PREVIOUS` are no longer read.** A `.env` that still sets them starts as before, and whoever runs the instance may remove the two lines.
- **The upgrade from an earlier build takes the export.** A data directory made by an earlier version that holds accounts does not start. Each person exports their catalog with the earlier version, whoever runs the instance empties the data directory and starts this one, and each person creates their catalog again and imports the archive. The export leaves out the conversation, the verdicts, the Before you buy sessions, the AI use and the passkeys, so those are lost.
- **The code is smaller:** no key parameter, no sealing or opening of values, no rewrap at start, and about 1,250 lines fewer with the tests.
- **The filters and the searches could move into SQL later,** now that the database can read the fields. Nothing here moves them: they still run in Python and numpy over the account's rows.
- **The `sqlite3` shell shows the content,** which helps whoever debugs an instance, and is one more reason to keep the directory to whoever runs it.
- **No route, API model or screen changes.** `cryptography` stays, for the Argon2id hashes. No new dependency and no new external service.
