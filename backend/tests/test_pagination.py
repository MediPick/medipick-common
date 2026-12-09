"""Page-size caps shared by every list endpoint."""
import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient

from medipick_core.pagination import MAX_PAGE_SIZE, PageParams, page_params
from medipick_core.schemas.common import PaginationMeta

app = FastAPI()


@app.get("/items")
def items(params: PageParams = Depends(page_params)):
    return {"page": params.page, "limit": params.limit, "offset": params.offset}


client = TestClient(app)


def test_default_limit_is_the_cap_so_existing_screens_see_the_same_rows():
    assert client.get("/items").json() == {"page": 1, "limit": MAX_PAGE_SIZE, "offset": 0}


def test_offset_follows_page():
    assert client.get("/items?page=3&limit=20").json()["offset"] == 40


@pytest.mark.parametrize("query", ["limit=0", f"limit={MAX_PAGE_SIZE + 1}", "page=0"])
def test_out_of_range_values_are_rejected(query):
    assert client.get(f"/items?{query}").status_code == 422


def test_meta_total_pages():
    assert PaginationMeta.build(1, 100, 0).totalPages == 0
    assert PaginationMeta.build(1, 100, 100).totalPages == 1
    assert PaginationMeta.build(2, 100, 101).totalPages == 2
