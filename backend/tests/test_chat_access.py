"""Who may open an order chat: the order's customer, staff rostered at the branch,
and owners of the same company — never investors or other pharmacies."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from medipick_core import rbac
from medipick_core.exceptions import MediPickException
from medipick_core.models.user import UserRole
from medipick_core.services.chat_service import chat_service


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)


class FakeDB:
    def __init__(self, profiles=(), pharmacies=()):
        self.profiles = list(profiles)
        self.pharmacies = {p.id: p for p in pharmacies}

    async def execute(self, _stmt):
        rows = sorted(self.profiles, key=lambda p: (not p.is_owner, p.created_at))
        return _Result(rows)

    async def get(self, _model, key):
        return self.pharmacies.get(key)


def _pharmacy(company_id=None):
    return SimpleNamespace(id=uuid.uuid4(), company_id=company_id)


def _profile(pharmacy, role, is_owner=False, active=True):
    return SimpleNamespace(
        pharmacy_id=pharmacy.id, staff_role=role, is_owner=is_owner, is_active=active,
        created_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )


def _staff_user(role=UserRole.PHARMACIST):
    return SimpleNamespace(id=uuid.uuid4(), role=role, pharmacy_id=None, is_active=True)


def _order(pharmacy):
    return SimpleNamespace(id=uuid.uuid4(), pharmacy_id=pharmacy.id, customer_id=uuid.uuid4())


def _authorize(db, user, order):
    asyncio.run(chat_service._authorize_staff(db, user, order))


def test_rostered_pharmacist_can_open_the_chat():
    branch = _pharmacy()
    db = FakeDB([_profile(branch, rbac.STAFF_PHARMACIST)], [branch])
    _authorize(db, _staff_user(), _order(branch))


def test_staff_of_another_pharmacy_is_refused():
    mine, other = _pharmacy(), _pharmacy()
    db = FakeDB([_profile(mine, rbac.STAFF_PHARMACIST)], [mine, other])
    with pytest.raises(MediPickException) as exc:
        _authorize(db, _staff_user(), _order(other))
    assert exc.value.status_code == 403


def test_investor_cannot_read_patient_chats():
    branch = _pharmacy()
    db = FakeDB([_profile(branch, rbac.INVESTOR)], [branch])
    with pytest.raises(MediPickException) as exc:
        _authorize(db, _staff_user(UserRole.PHARMACY_STAFF), _order(branch))
    assert exc.value.status_code == 403


def test_company_owner_can_open_chats_of_a_sibling_branch():
    company = uuid.uuid4()
    home, sibling = _pharmacy(company), _pharmacy(company)
    db = FakeDB([_profile(home, rbac.OWNER_CHIEF, is_owner=True)], [home, sibling])
    _authorize(db, _staff_user(), _order(sibling))


def test_owner_cannot_reach_a_different_company():
    home, stranger = _pharmacy(uuid.uuid4()), _pharmacy(uuid.uuid4())
    db = FakeDB([_profile(home, rbac.OWNER_CHIEF, is_owner=True)], [home, stranger])
    with pytest.raises(MediPickException):
        _authorize(db, _staff_user(), _order(stranger))


def test_deactivated_staff_is_suspended():
    branch = _pharmacy()
    db = FakeDB([_profile(branch, rbac.STAFF_PHARMACIST, active=False)], [branch])
    with pytest.raises(MediPickException) as exc:
        _authorize(db, _staff_user(), _order(branch))
    assert exc.value.code == "ACCOUNT_SUSPENDED"


def test_only_slmc_roles_can_reply():
    branch = _pharmacy()
    cashier_db = FakeDB([_profile(branch, rbac.CASHIER)], [branch])
    pharmacist_db = FakeDB([_profile(branch, rbac.STAFF_PHARMACIST)], [branch])
    assert asyncio.run(chat_service.can_reply(cashier_db, _staff_user(UserRole.PHARMACY_STAFF))) is False
    assert asyncio.run(chat_service.can_reply(pharmacist_db, _staff_user())) is True
