"""Run independently with python -m app.worker."""
import logging
import asyncio
from time import sleep
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal
from app.lifecycle import advance_due


def advance_once():
    with SessionLocal.begin() as db:
        return advance_due(db)


async def run_embedded():
    """Free-hosting demo mode: run order transitions while the API is awake."""
    while True:
        try:
            await asyncio.to_thread(advance_once)
        except SQLAlchemyError:
            logging.warning("Embedded order simulator database unavailable, retrying")
        await asyncio.sleep(1)


def run():
    while True:
        try:
            count = advance_once()
            if not count:
                sleep(1)
        except SQLAlchemyError:
            logging.warning("Order database unavailable, retrying")
            sleep(5)


if __name__ == "__main__":
    run()
