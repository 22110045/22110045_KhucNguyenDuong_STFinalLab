from datetime import date, datetime, timedelta
from unittest.mock import Mock
import pytest

from app import rules
from app.rules import MAX_FILE_BYTES, parse_date, photo_error
from app.service import AppError, LoanService, Mailer, MemoryRepo

TODAY = date(2026, 12, 28)
ITEMS = [
    {"id": 1, "name": "Laptop Dell", "category": "COMPUTER", "level": "HIGH", "stock": 5, "active": True},
    {"id": 5, "name": "Micro không dây", "category": "AUDIO", "level": "NORMAL", "stock": 4, "active": True},
    {"id": 6, "name": "Loa kéo", "category": "AUDIO", "level": "NORMAL", "stock": 1, "active": True},
    {"id": 7, "name": "Micro cài áo", "category": "AUDIO", "level": "NORMAL", "stock": 6, "active": False},
]
AN = {"username": "sv01", "name": "Nguyễn An", "role": "STUDENT", "club": False}
BINH = {"username": "sv02", "name": "Trần Bình", "role": "STUDENT", "club": True}


def make_service(mailer=None, now_dt=datetime(2026, 12, 28, 9, 0)):
    # Stub: cố định đồng hồ now; Fake: MemoryRepo trong bộ nhớ
    return LoanService(MemoryRepo([dict(i) for i in ITEMS]), mailer or Mailer(), now=lambda: now_dt)


def valid_payload(item_id=5, quantity=1, days=3, day=TODAY, purpose="Thực hành cuối kỳ môn Kiểm thử"):
    return {"item_id": item_id, "quantity": quantity, "date": day.isoformat(), "days": days, "purpose": purpose}


# --- REQ-02: tìm kiếm không phân biệt hoa thường ---
@pytest.mark.req("REQ-02")
@pytest.mark.parametrize("keyword,expected", [
    ("Laptop", True),
    ("laptop", True),
    ("  laptop  ", True),
    ("projector", False),
])
def test_match_name(keyword, expected):
    assert rules.match_name("Laptop Dell", keyword) is expected


# --- REQ-04: EP / BVA ---
@pytest.mark.req("REQ-04")
@pytest.mark.parametrize("qty,valid", [(0, False), (1, True), (3, True), (4, False), ("1", False), (True, False)])
def test_quantity_bva(qty, valid):
    errs = rules.loan_errors(valid_payload(quantity=qty), TODAY)
    assert ("quantity" not in errs) is valid


@pytest.mark.req("REQ-04")
@pytest.mark.parametrize("offset,valid", [(-1, False), (0, True), (7, True), (8, False)])
def test_date_bva(offset, valid):
    errs = rules.loan_errors(valid_payload(day=TODAY + timedelta(days=offset)), TODAY)
    assert ("date" not in errs) is valid


@pytest.mark.req("REQ-04")
@pytest.mark.parametrize("days,valid", [(0, False), (1, True), (14, True), (15, False)])
def test_days_bva(days, valid):
    errs = rules.loan_errors(valid_payload(days=days), TODAY)
    assert ("days" not in errs) is valid


@pytest.mark.req("REQ-04")
@pytest.mark.parametrize("length,valid", [(9, False), (10, True), (200, True), (201, False)])
def test_purpose_bva(length, valid):
    errs = rules.loan_errors(valid_payload(purpose="a" * length), TODAY)
    assert ("purpose" not in errs) is valid


# --- REQ-05: Decision Table tiền cọc & phí trễ ---
@pytest.mark.req("REQ-05")
@pytest.mark.parametrize("level,qty,is_club,expected", [
    ("HIGH", 1, False, 500_000),
    ("HIGH", 2, True, 500_000),
    ("NORMAL", 1, False, 100_000),
    ("NORMAL", 2, True, 100_000),
])
def test_deposit(level, qty, is_club, expected):
    assert rules.deposit(level, qty, is_club) == expected


@pytest.mark.req("REQ-05")
@pytest.mark.parametrize("level,qty,late_days,is_club,expected", [
    ("HIGH", 1, 0, False, 0),
    ("HIGH", 1, -2, False, 0),
    ("HIGH", 2, 2, False, 120_000),
    ("HIGH", 2, 1, True, 0),
    ("HIGH", 2, 2, True, 60_000),
    ("HIGH", 3, 10, False, 500_000),  # chạm trần cả phiếu (sẽ đỏ ở v1 -> DEF-01)
    ("NORMAL", 1, 5, False, 50_000),
    ("NORMAL", 2, 3, True, 40_000),
])
def test_late_fee(level, qty, late_days, is_club, expected):
    assert rules.late_fee(level, qty, late_days, is_club) == expected


# --- REQ-08: State Transition Table (6 × 5 = 30 tổ hợp) ---
STATES = ["REQUESTED", "APPROVED", "BORROWED", "REJECTED", "CANCELLED", "RETURNED"]
ACTIONS = ["approve", "reject", "cancel", "handover", "return"]
VALID_TRANS = {
    ("REQUESTED", "approve"): "APPROVED",
    ("REQUESTED", "reject"): "REJECTED",
    ("REQUESTED", "cancel"): "CANCELLED",
    ("APPROVED", "cancel"): "CANCELLED",
    ("APPROVED", "handover"): "BORROWED",
    ("BORROWED", "return"): "RETURNED",
}


@pytest.mark.req("REQ-08")
@pytest.mark.parametrize("status", STATES)
@pytest.mark.parametrize("action", ACTIONS)
def test_state_transition_matrix(status, action):
    assert rules.next_status(status, action) == VALID_TRANS.get((status, action))


# --- REQ-06, REQ-07, REQ-10: Service với Mock/Stub/Fake ---
@pytest.mark.req("REQ-06")
def test_rejected_releases_stock():
    svc = make_service()
    svc.create(AN, valid_payload(item_id=6, quantity=1))
    svc.review(1, "reject", "an@edu.test")
    assert svc.item(6)["available"] == 1  # sẽ đỏ ở v1 -> DEF-03


@pytest.mark.req("REQ-07")
def test_max_3_items_boundary():
    svc = make_service()
    svc.create(AN, valid_payload(item_id=5, quantity=2))
    loan = svc.create(AN, valid_payload(item_id=5, quantity=1))  # tổng đúng 3 (sẽ đỏ ở v1 -> DEF-04)
    assert loan["status"] == "REQUESTED"


@pytest.mark.req("REQ-10")
def test_approve_sends_one_email():
    mailer = Mock(spec=Mailer)
    svc = make_service(mailer=mailer)
    svc.create(AN, valid_payload())
    svc.review(1, "approve", "an@edu.test")
    mailer.send.assert_called_once()


@pytest.mark.req("REQ-10")
def test_invalid_transition_no_email():
    mailer = Mock(spec=Mailer)
    svc = make_service(mailer=mailer)
    svc.create(AN, valid_payload())
    with pytest.raises(AppError):
        svc.review(1, "return", "an@edu.test")
    mailer.send.assert_not_called()


@pytest.mark.req("REQ-10")
def test_mail_error_does_not_break_approve():
    mailer = Mock(spec=Mailer)
    mailer.send.side_effect = OSError("SMTP down")
    svc = make_service(mailer=mailer)
    svc.create(AN, valid_payload())
    loan = svc.review(1, "approve", "an@edu.test")
    assert loan["status"] == "APPROVED"


# --- Bổ sung cho coverage app.rules đạt 100% ---
@pytest.mark.req("REQ-04")
@pytest.mark.parametrize("raw", ["not-a-date", "2026-13-40", None])
def test_parse_date_invalid(raw):
    assert parse_date(raw) is None


@pytest.mark.req("REQ-11")
@pytest.mark.parametrize("name,content,expected", [
    ("card.jpg", b"\xff\xd8\xff" + b"0" * 10, None),
    ("CARD.JPEG", b"\xff\xd8\xff" + b"0" * (MAX_FILE_BYTES - 3), None),
    ("card.PNG", b"\x89PNG" + b"0" * 10, None),
    ("fake.jpg", b"not-a-jpg", "Ảnh thẻ phải là file JPG hoặc PNG"),
    ("note.txt", b"\xff\xd8\xff" + b"0" * 10, "Ảnh thẻ phải là file JPG hoặc PNG"),
    ("big.jpg", b"\xff\xd8\xff" + b"0" * (MAX_FILE_BYTES - 2), "Ảnh tối đa 2 MB"),
])
def test_photo_error(name, content, expected):
    assert photo_error(name, content) == expected