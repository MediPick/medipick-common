"""
MediPick Core — List pagination shared by both backends.

Every list endpoint takes `page` (>= 1) and `limit` (1..MAX_PAGE_SIZE) and answers with
PaginatedResponse ({ success, data, meta: { page, limit, total, totalPages } }).
The default limit equals the cap, so screens that read `data` without paging keep
seeing the same rows they did before the cap existed.
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Query
from sqlalchemy import Result, Select
from sqlalchemy.ext.asyncio import AsyncSession

MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class PageParams:
    page: int = 1
    limit: int = MAX_PAGE_SIZE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit


def page_params(
    page: int = Query(1, ge=1, description="1-based page number"),
    limit: int = Query(MAX_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description=f"Rows per page (max {MAX_PAGE_SIZE})"),
) -> PageParams:
    return PageParams(page=page, limit=limit)


async def paged(db: AsyncSession, stmt: Select, count_stmt: Select, params: PageParams) -> tuple[Result, int]:
    """Run `count_stmt` for the total and `stmt` windowed to one page. `stmt` must have a stable order_by."""
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    result = await db.execute(stmt.limit(params.limit).offset(params.offset))
    return result, total
