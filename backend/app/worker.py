"""Run independently with python -m app.worker."""
import logging
from time import sleep
from sqlalchemy.exc import OperationalError

from app.db import SessionLocal
from app.lifecycle import advance_due


def run():
    while True:
        try:
            with SessionLocal.begin() as db:
                count = advance_due(db)
            if not count:
                sleep(1)
        except OperationalError:
            logging.warning("Order database unavailable, retrying")
            sleep(5)


if __name__ == "__main__":
    run()
