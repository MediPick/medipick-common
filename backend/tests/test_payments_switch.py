"""Online payment code stays in place but is switched off until ONLINE_PAYMENTS_ENABLED=true."""
import pytest

from medipick_core.config import CoreSettings, configure_core
from medipick_core.exceptions import MediPickException
from medipick_core.services.payment_service import PaymentService


def test_online_payment_is_off_by_default():
    with pytest.raises(MediPickException) as exc:
        PaymentService.ensure_online_enabled()
    assert exc.value.status_code == 400
    assert exc.value.code == "PAYMENT_METHOD_UNAVAILABLE"


def test_online_payment_can_be_switched_on():
    configure_core(CoreSettings(APP_ENV="development", ONLINE_PAYMENTS_ENABLED=True))
    PaymentService.ensure_online_enabled()  # no error
