# ADR-0041: A photo is deleted after the commit that lets go of it, and the start deletes what a failure left

**Status:** Accepted · 2026-12-10

It supersedes [ADR-0027](0027-periodic-jobs.md), its queue of photo deletions and its periodic jobs. The [simplification review](../simplification-review.md) weighed it before the first public release.

## Context

- **What ADR-0027 built.** A photo that no row named any more went through a queue, the table `photo_deletions`, written in the transaction that let go of it: the deletion of an item, the replacement of its photo, a replacing import and the deletion of an account. The request emptied its account's queue in a background task after its response, and a periodic job of `app/periodic.py` emptied every account's at the start and every five minutes. `PERIODIC_JOBS` turned the jobs off.
- **It was written for the cloud.** The photos were objects in Supabase's storage, a service that could be down while the database answered, and a deleted account had no credential left to try again with. Today the photos are files in the data directory, on the disk that holds the database, in the same container ([ADR-0033](0033-one-image-with-sqlite.md)). A deletion there fails with the disk itself, such as a wrong permission or a failing disk, which the database shares.
- **The queue was the only periodic job.** The scheduled backfill that ADR-0027 foresaw never came.
- **The gaps it left:** a replacement whose commit failed deleted its new photo directly, and when that failed too, the photo had neither a row nor a queue entry. A crash between an import's photos and its commit, and a write that stopped halfway, left files that nothing deleted either.
- **The app is for personal use** ([ADR-0039](0039-no-encryption-at-rest.md)), and whoever runs an instance restarts it with each upgrade.
- **What it cost:** a table with a migration, two modules, four background tasks, a setting and their tests.
- **The alternatives weighed:**
  - **Keep the queue without the periodic job:** a photo whose deletion failed would wait for its account's next deletion, and the table, the tasks and the gaps would stay.
  - **A sweep on a timer as well as at the start:** the periodic jobs again, for files that cost only space.

## Decision

- **A photo is deleted after the commit, at best effort.** Each request that lets go of a photo deletes the file once its transaction has committed, in the request itself or in a background task after the response:
  - the deletion of an item: its photo
  - the replacement of a photo: the old one, after the commit that names the new one. The new file is written before the commit, as before.
  - a replacing import: the photos of the items it replaced
  - the deletion of an account: its whole folder, through `PhotoStore.delete_account()`
- **A failed deletion is logged by its type alone,** since a photo's path holds the account ID, and never fails the request: the rows are gone, and the file waits for the next start.
- **One sweep at the start, before the app serves.** The lifespan runs it, so it runs in development too, where `app.start` does not, once the database is reachable and before the first request. It deletes, under the photo directory:
  - the files that no `items.photo_file` of their account names
  - the folders of the accounts that no longer exist
  - the `*.tmp` files of a write that stopped halfway
- **How the sweep works:** it reads the names of every account's photos in one query, compares them with the directory, and deletes in a worker thread. A missing or empty photo directory is no error. It logs how many photos, folders and temporary files it deleted, never a path, and a failure is logged by its type and does not stop the start.
- **What goes:** the table `photo_deletions`, which a migration drops, `app/catalog/photo_deletions.py`, `app/periodic.py`, the four background tasks that emptied an account's queue, and the setting `PERIODIC_JOBS`.
- **What stands:** the photo store's write, to a temporary file that is synced and renamed, its errors without the path, the thumbnail in the item's row, and the deletion of an account in one commit, which ends its sign-ins at once.

## Consequences

- **A photo whose deletion failed waits for the next start.** It costs only space, and nothing tells the person. A stop between a commit and its deletion leaves the file to the same next start.
- **The sweep closes the gaps that ADR-0027 left:** a replacement whose commit failed, a crash between an import's photos and its commit, and a write that stopped halfway each leave files that no row names, and the next start deletes them.
- **No request races the sweep,** because it ends before the first one. The app runs one process ([architecture.md](../architecture.md#scalability-one-process-and-what-sqlite-allows)). A second process that started while another served could delete a photo written before its commit, so a second process would need the sweep to change.
- **A deployment migrates:** the table goes, with the rows it holds, and the first start's sweep deletes the photos that they named. No setting is needed. A `.env` that still sets `PERIODIC_JOBS` starts as before, and whoever runs the instance may remove the line.
- **The backend does no work on its own between requests.** A scheduled job, such as the backfill, would need a mechanism of its own again.
- **Fewer parts, about as many lines.** A table, a loop of jobs, four background tasks and a setting go; the sweep and its tests take about the lines they freed. No new dependency and no new external service.
