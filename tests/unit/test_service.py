"""Unit test cho LoanService (app/service.py), dùng kho giả, mailer giả và đồng hồ cố định."""
from datetime import datetime
from unittest.mock import Mock

import pytest

from app.service import AppError, LoanService, Mailer, MemoryRepo

FIXED_NOW = datetime(2027, 1, 10, 9, 0)

ITEMS = [
    {"id": 1, "name": "Arduino Uno", "stock": 5, "level": "NORMAL", "active": True},
]

SV01 = {"username": "sv01", "club": False}
SV02 = {"username": "sv02", "club": False}


def make_service(mailer=None, now=lambda: FIXED_NOW):
    repo = MemoryRepo([dict(i) for i in ITEMS])
    mail = mailer if mailer is not None else Mailer()
    return LoanService(repo, mail, now=now), repo, mail


def loan_payload(item_id=1, quantity=1, day="2027-01-10", days=2, purpose="Thực hành vi điều khiển"):
    return {
        "item_id": item_id,
        "quantity": quantity,
        "date": day,
        "days": days,
        "purpose": purpose,
    }


def test_review_approve_twice_raises_409_and_sends_email_once():
    """DEF-05: duyệt lặp phiếu đã APPROVED phải lỗi 409 và không gửi email thứ hai."""
    service, _, mailer = make_service()
    loan = service.create(SV01, loan_payload(quantity=1))

    # Lần 1: REQUESTED -> APPROVED, gửi đúng 1 email
    approved = service.review(loan["id"], "approve", "sv01@example.edu")
    assert approved["status"] == "APPROVED"
    assert len(mailer.outbox) == 1
    assert mailer.outbox[0][0] == "sv01@example.edu"
    assert "approve" in mailer.outbox[0][1]

    # Lần 2: phải báo 409 và outbox vẫn chỉ có 1 email
    with pytest.raises(AppError) as exc_info:
        service.review(loan["id"], "approve", "sv01@example.edu")

    assert exc_info.value.status == 409
    assert "APPROVED" in exc_info.value.message
    assert len(mailer.outbox) == 1


def test_review_reject_then_approve_raises_409_without_extra_email():
    service, _, mailer = make_service()
    loan = service.create(SV01, loan_payload(quantity=1))

    service.review(loan["id"], "reject", "sv01@example.edu")
    assert len(mailer.outbox) == 1

    with pytest.raises(AppError) as exc_info:
        service.review(loan["id"], "approve", "sv01@example.edu")

    assert exc_info.value.status == 409
    assert len(mailer.outbox) == 1


def test_review_email_oserror_does_not_fail_approval():
    """Email lỗi mạng (OSError) không được làm hỏng việc chuyển trạng thái phiếu."""
    failing_mailer = Mock()
    failing_mailer.send.side_effect = OSError("SMTP unavailable")
    service, _, _ = make_service(mailer=failing_mailer)
    loan = service.create(SV01, loan_payload(quantity=1))

    updated = service.review(loan["id"], "approve", "sv01@example.edu")

    assert updated["status"] == "APPROVED"
    failing_mailer.send.assert_called_once()


def test_rejected_loan_releases_stock():
    """DEF-03: phiếu REJECTED không được tiếp tục giữ tồn kho."""
    service, _, _ = make_service()
    loan = service.create(SV01, loan_payload(quantity=2))
    assert service.item(1)["available"] == 3

    service.review(loan["id"], "reject", "sv01@example.edu")
    assert service.item(1)["available"] == 5


def test_student_max_3_items_boundary():
    """DEF-04: giữ đúng 3 thiết bị thì được, thiết bị thứ 4 phải trả 409."""
    service, _, _ = make_service()
    service.create(SV01, loan_payload(quantity=3))

    with pytest.raises(AppError) as exc_info:
        service.create(SV01, loan_payload(quantity=1))

    assert exc_info.value.status == 409


def test_cancel_other_student_loan_raises_403():
    service, _, _ = make_service()
    loan = service.create(SV01, loan_payload(quantity=1))

    with pytest.raises(AppError) as exc_info:
        service.cancel(SV02, loan["id"])

    assert exc_info.value.status == 403


def test_return_late_calculates_fee_with_fixed_clock():
    now_holder = [datetime(2027, 1, 10, 9, 0)]
    service, _, _ = make_service(now=lambda: now_holder[0])
    loan = service.create(SV01, loan_payload(quantity=1, day="2027-01-10", days=2))
    service.review(loan["id"], "approve", "sv01@example.edu")
    service.review(loan["id"], "handover", "sv01@example.edu")

    # Hạn trả là 2027-01-12; trả ngày 2027-01-15 -> trễ 3 ngày x 10.000đ = 30.000đ
    now_holder[0] = datetime(2027, 1, 15, 9, 0)
    returned = service.review(loan["id"], "return", "sv01@example.edu")

    assert returned["status"] == "RETURNED"
    assert returned["late_fee"] == 30_000