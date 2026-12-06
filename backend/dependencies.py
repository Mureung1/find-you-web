import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from .db import connect
from .matching import region_exists
from .models import CandidateQuery


def database(request: Request, response: Response) -> Iterator[sqlite3.Connection]:
    response.headers["Cache-Control"] = "no-store"
    with closing(connect(request.app.state.db_path)) as db:
        yield db


DB = Annotated[sqlite3.Connection, Depends(database)]


def require_location(db: sqlite3.Connection, location_id: str) -> None:
    if db.execute("SELECT 1 FROM locations WHERE location_id = ?", (location_id,)).fetchone() is None:
        raise HTTPException(status_code=422, detail="목록에 있는 동네를 선택해 주세요.")


def require_candidate_scope(db: sqlite3.Connection, query: CandidateQuery) -> None:
    if query.location_id is not None:
        require_location(db, query.location_id)
    elif query.region is None or not region_exists(db, query.region):
        raise HTTPException(status_code=422, detail="목록에 있는 지역을 선택해 주세요.")


@contextmanager
def write_transaction(db: sqlite3.Connection) -> Iterator[None]:
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield
