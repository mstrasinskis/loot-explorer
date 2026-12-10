# ADR-0027: Periodic jobs run in the backend's process, and the photos to delete go through a queue

**Status:** Superseded by [ADR-0041](0041-photos-deleted-after-the-commit.md) · 2026-12-10

## Context

- **The backend did nothing between requests.** A background task runs once, after its response, in the process that took the request, and nothing runs it again, so its failure is final.
- **Photos got lost.** The deletion of an account or an item, and the replacement of a photo, removed the photo from the store after the commit. A failure of the store, such as a full disk, a permission or Supabase down, left a photo that no row named and that nothing would try again. A deleted account also had no token left to try with. The security review found it (SR-11).
- **Other work waits for the same thing:** `app.search.backfill` repairs the embeddings that a background task failed to write, and nothing schedules it.
- **The alternatives weighed:**
  - **A flag on the account, "to be deleted",** with a sweep: it covers the account, not the photos of the items, and needs the same sweep.
  - **The database:** `pg_cron` and `pg_net` exist on Supabase and not in the local database. The database cannot reach the directory store's files, and it would need the Supabase secret key. Deleting a row of Storage's own tables leaves the object behind.
  - **A worker service or a Render Cron Job:** a second service to deploy and pay for, for a few queries every few minutes.
  - **A scheduling library, such as APScheduler:** a dependency for what a loop does.

## Decision

- **Periodic jobs run in the backend's process.** In `app/periodic.py`, a job is a name, an interval and a function without arguments. The lifespan builds the jobs over the app's state, and `running()` runs each in an asyncio task of its own, at startup and then at each interval, until the app stops.
- **A failed run is logged by its type alone,** since a message can hold an account ID or a path, and the job runs again at its next interval.
- **`PERIODIC_JOBS`,** on by default, turns the jobs off. The tests turn them off, and run a job themselves.
- **A job is safe to run again, and to run beside a request that does the same,** because a run can fail halfway, and a request may do a job's work for its own account.
- **The photos to delete go through a queue, `photo_deletions`:**
  - **A row** holds an account's ID and a photo's name, or no name for the account's whole folder. It has no foreign key, since it outlives its account.
  - **Who writes it:** the deletion of an item, the replacement of its photo and the deletion of an account, each in the transaction that removes the photo's row, so the commit cannot lose it.
  - **The order:** a photo goes from the store first and from the queue after.
- **Who empties the queue:**
  - **The request,** in a background task after its response, deletes its account's queued photos, so in the normal case the photos go at once.
  - **The periodic job,** at startup and every five minutes, deletes what a failure left.
- **The deletion of an account is one commit:** its row with every row of it through the cascades, and the queue's row for its folder. The token stops working at once.

## Consequences

- **A failure of the store no longer loses a photo, and no longer fails the request:** the photo goes at the next run that reaches the store. The person cannot see when.
- **The jobs run only while the server runs.** On the author's machine, a photo queued before a stop goes at the next start.
- **With several instances, each runs every job.** The photo deletions allow it, since deleting a deleted photo is no error. A job that must run once would need a lock in the database.
- **One failure is left:** a replacement whose commit fails deletes its new photo directly. When that deletion fails too, the photo has neither a row nor a queue entry.
- **A deployment migrates,** the queue's table, and sets no variable.
- **The next job,** such as a scheduled `app.search.backfill`, is a function and an entry in the lifespan's list.
- **No new dependency and no new external service.**
