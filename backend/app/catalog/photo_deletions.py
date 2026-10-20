"""The queue of the photos to delete from the store (ADR-0027).

A deletion that lets go of a photo, the deletion of an item or an account or the replacement of
a photo, adds it to `photo_deletions` in the transaction that removes its row, so the commit
cannot lose it. The request then deletes its account's queued photos in a background task, and
the periodic job deletes whatever a failure left, at startup and every few minutes. A photo goes
from the store first and from the queue after, so a failure leaves it queued for the next run.
"""

import json
import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.photos import PhotoStore
from app.db import SessionFactory
from app.models import PhotoDeletion

# How often the periodic job empties the queue
INTERVAL_SECONDS = 5 * 60

logger = logging.getLogger(__name__)


def queue_photo_deletion(
    session: AsyncSession, account_id: uuid.UUID, photo_file: str | None
) -> None:
    """Queue a photo of the account, or with None its whole folder, in the session's transaction."""
    session.add(PhotoDeletion(account_id=account_id, photo_file=photo_file))


async def delete_queued_photos(
    open_session: SessionFactory, photos: PhotoStore, account_id: uuid.UUID | None = None
) -> None:
    """Delete the queued photos of the account, or of every account, from the store, and each
    one's row after it. A failure leaves the row for the next run and is logged by its type,
    because a message can hold the path, and the path the account ID. It never raises, so a
    request's background task cannot fail on it."""
    errors: list[str] = []
    try:
        async with open_session() as session:
            query = select(PhotoDeletion).order_by(PhotoDeletion.id)
            if account_id is not None:
                query = query.where(PhotoDeletion.account_id == account_id)
            queued = (await session.scalars(query)).all()
            # No transaction stays open while the store answers.
            await session.commit()
            for deletion in queued:
                try:
                    if deletion.photo_file is None:
                        await photos.delete_account(deletion.account_id)
                    else:
                        await photos.delete(deletion.account_id, deletion.photo_file)
                    await session.execute(
                        delete(PhotoDeletion).where(PhotoDeletion.id == deletion.id)
                    )
                    await session.commit()
                except Exception as error:
                    await session.rollback()
                    errors.append(type(error).__name__)
    except Exception as error:
        errors.append(type(error).__name__)
    if errors:
        logger.warning(
            "photo deletions %s", json.dumps({"failed": len(errors), "errors": sorted(set(errors))})
        )
