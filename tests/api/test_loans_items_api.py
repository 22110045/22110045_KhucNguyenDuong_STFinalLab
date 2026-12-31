"""API test cho thiết bị, phiếu mượn, phân quyền và xử lý lỗi HTTP của EduLend."""
import base64
from datetime import date, timedelta

import pytest
import requests

from config import settings

VALID_JPG = base64.b64encode(b"\xff\xd8\xff\xe0edulend").decode()
VALID_PNG_OVER_2MB = base64.b64encode(b"\x89PNG" + b"0" * 2_000_001).decode()
FAKE_JPG = base64.b64encode(b"not-a-real-jpg").decode()


def login(base_url, username, password="123456"):
    session = requests.Session()
    r = session.post(
        f"{base_url}/api/login",
        json={"username": username, "password": password},
        timeout=settings.TIMEOUT,
    )
    assert r.status_code == 200, r.text
    return session


def valid_payload(item_id=5, quantity=1, day=None, days=2, purpose="Thực hành môn học ở phòng lab", photo=None):
    data = {
        "item_id": item_id,
        "quantity": quantity,
        "date": day if day is not None else date.today().isoformat(),
        "days": days,
        "purpose": purpose,
    }
    if photo is not None:
        data["photo"] = photo
    return data


def create_loan(session, base_url, **kwargs):
    r = session.post(f"{base_url}/api/loans", json=valid_payload(**kwargs), timeout=settings.TIMEOUT)
    assert r.status_code == 201, r.text
    return r


# ---------- 1. Danh mục & tìm kiếm thiết bị (8 tests) ----------
def test_items_list_returns_all_7_items(fresh):
    r = requests.get(f"{fresh}/api/items", timeout=settings.TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 7
    assert len(body["items"]) == 7


def test_items_filter_by_category(fresh):
    r = requests.get(f"{fresh}/api/items", params={"category": "AUDIO"}, timeout=settings.TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 3
    assert all(item["category"] == "AUDIO" for item in body["items"])


def test_items_filter_available_excludes_zero_stock_and_inactive(fresh):
    r = requests.get(f"{fresh}/api/items", params={"available": "1"}, timeout=settings.TIMEOUT)
    assert r.status_code == 200
    ids = {item["id"] for item in r.json()["items"]}
    assert ids == {1, 2, 3, 5, 6}  # loại id=4 (stock=0) và id=7 (active=False)


def test_items_invalid_category_returns_422(fresh):
    r = requests.get(f"{fresh}/api/items", params={"category": "INVALID"}, timeout=settings.TIMEOUT)
    assert r.status_code == 422
    assert "category" in r.json()["fields"]


def test_items_search_case_insensitive_and_trimmed(fresh):
    """DEF-02: tìm kiếm không phân biệt hoa thường và bỏ khoảng trắng thừa."""
    r = requests.get(f"{fresh}/api/items", params={"q": "  LAPTOP  "}, timeout=settings.TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Laptop Dell"


def test_items_search_no_match_returns_empty(fresh):
    r = requests.get(f"{fresh}/api/items", params={"q": "khong_ton_tai_xyz"}, timeout=settings.TIMEOUT)
    assert r.status_code == 200
    assert r.json() == {"items": [], "total": 0}


def test_item_detail_valid(fresh):
    r = requests.get(f"{fresh}/api/items/1", timeout=settings.TIMEOUT)
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == 1
    assert body["name"] == "Laptop Dell"
    assert body["available"] == 5


def test_item_detail_not_found_returns_404(fresh):
    r = requests.get(f"{fresh}/api/items/999", timeout=settings.TIMEOUT)
    assert r.status_code == 404


# ---------- 2. Tạo phiếu, validation, ảnh thẻ & giới hạn kho (16 tests) ----------
@pytest.mark.parametrize(
    "override,expected_field",
    [
        ({"quantity": 0}, "quantity"),
        ({"quantity": 4}, "quantity"),
        ({"quantity": True}, "quantity"),
        ({"days": 15}, "days"),
        ({"day": "not-a-date"}, "date"),
        ({"day": "__PAST__"}, "date"),
        ({"day": "__TOO_FAR__"}, "date"),
        ({"purpose": "ngắn"}, "purpose"),
    ],
)
def test_create_loan_validation_errors(fresh, override, expected_field):
    sv01 = login(fresh, "sv01")
    payload = valid_payload(**override)
    if payload["date"] == "__PAST__":
        payload["date"] = (date.today() - timedelta(days=1)).isoformat()
    elif payload["date"] == "__TOO_FAR__":
        payload["date"] = (date.today() + timedelta(days=8)).isoformat()
    r = sv01.post(f"{fresh}/api/loans", json=payload, timeout=settings.TIMEOUT)
    assert r.status_code == 422
    assert expected_field in r.json()["fields"]


def test_create_high_item_missing_photo_returns_422(fresh):
    sv01 = login(fresh, "sv01")
    r = sv01.post(f"{fresh}/api/loans", json=valid_payload(item_id=1), timeout=settings.TIMEOUT)
    assert r.status_code == 422
    assert "photo" in r.json()["fields"]


def test_create_high_item_fake_photo_returns_422(fresh):
    sv01 = login(fresh, "sv01")
    payload = valid_payload(item_id=1, photo={"name": "card.jpg", "content": FAKE_JPG})
    r = sv01.post(f"{fresh}/api/loans", json=payload, timeout=settings.TIMEOUT)
    assert r.status_code == 422
    assert "photo" in r.json()["fields"]


def test_create_high_item_oversized_photo_returns_422(fresh):
    sv01 = login(fresh, "sv01")
    payload = valid_payload(item_id=1, photo={"name": "card.png", "content": VALID_PNG_OVER_2MB})
    r = sv01.post(f"{fresh}/api/loans", json=payload, timeout=settings.TIMEOUT)
    assert r.status_code == 422
    assert "photo" in r.json()["fields"]


def test_create_high_item_with_valid_jpg_and_club_deposit(fresh):
    sv02 = login(fresh, "sv02")  # club=True -> giảm 50% tiền cọc (500.000 -> 250.000)
    r = create_loan(sv02, fresh, item_id=1, quantity=1, photo={"name": "card.jpg", "content": VALID_JPG})
    loan = r.json()
    assert loan["status"] == "REQUESTED"
    assert loan["deposit"] == 250_000
    assert r.headers["Location"] == f"/api/loans/{loan['id']}"


def test_create_normal_item_returns_201_and_location(fresh):
    sv01 = login(fresh, "sv01")
    r = create_loan(sv01, fresh, item_id=5, quantity=2)
    loan = r.json()
    assert loan["status"] == "REQUESTED"
    assert loan["deposit"] == 200_000
    assert r.headers["Location"] == f"/api/loans/{loan['id']}"


def test_create_loan_inactive_item_returns_409(fresh):
    sv01 = login(fresh, "sv01")
    r = sv01.post(f"{fresh}/api/loans", json=valid_payload(item_id=7), timeout=settings.TIMEOUT)
    assert r.status_code == 409


def test_create_loan_insufficient_stock_returns_409(fresh):
    sv01 = login(fresh, "sv01")
    r = sv01.post(f"{fresh}/api/loans", json=valid_payload(item_id=6, quantity=2), timeout=settings.TIMEOUT)
    assert r.status_code == 409


def test_create_loan_limit_3_items_def04(fresh):
    """DEF-04: giữ đúng 3 thiết bị được phép, cái thứ 4 bị 409 dù kho vẫn còn."""
    sv01 = login(fresh, "sv01")
    create_loan(sv01, fresh, item_id=5, quantity=3)  # kho item 5 còn 1
    r = sv01.post(f"{fresh}/api/loans", json=valid_payload(item_id=5, quantity=1), timeout=settings.TIMEOUT)
    assert r.status_code == 409


# ---------- 3. Vòng đời phiếu, phân quyền & IDOR (12 tests) ----------
def test_loan_list_scoped_by_role(fresh):
    sv01 = login(fresh, "sv01")
    sv02 = login(fresh, "sv02")
    staff = login(fresh, "staff")
    create_loan(sv01, fresh, item_id=5, quantity=1)
    create_loan(sv02, fresh, item_id=6, quantity=1)

    mine = sv01.get(f"{fresh}/api/loans", timeout=settings.TIMEOUT).json()
    assert mine["total"] == 1
    assert mine["items"][0]["user"] == "sv01"

    everyone = staff.get(f"{fresh}/api/loans", timeout=settings.TIMEOUT).json()
    assert everyone["total"] == 2


def test_get_loan_owner_and_staff_allowed(fresh):
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    assert sv01.get(f"{fresh}/api/loans/{loan_id}", timeout=settings.TIMEOUT).status_code == 200
    assert staff.get(f"{fresh}/api/loans/{loan_id}", timeout=settings.TIMEOUT).status_code == 200


def test_get_loan_idor_other_student_returns_403(fresh):
    """DEF-06: sinh viên khác không được xem chi tiết phiếu của sv01."""
    sv01 = login(fresh, "sv01")
    sv02 = login(fresh, "sv02")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    r = sv02.get(f"{fresh}/api/loans/{loan_id}", timeout=settings.TIMEOUT)
    assert r.status_code == 403


def test_cancel_loan_idor_other_student_returns_403(fresh):
    """DEF-06: sinh viên khác không được hủy phiếu của sv01."""
    sv01 = login(fresh, "sv01")
    sv02 = login(fresh, "sv02")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    r = sv02.post(f"{fresh}/api/loans/{loan_id}/cancel", timeout=settings.TIMEOUT)
    assert r.status_code == 403


def test_staff_cannot_create_or_cancel_loan(fresh):
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    assert staff.post(f"{fresh}/api/loans", json=valid_payload(), timeout=settings.TIMEOUT).status_code == 403
    assert staff.post(f"{fresh}/api/loans/{loan_id}/cancel", timeout=settings.TIMEOUT).status_code == 403


def test_student_cannot_review_loan(fresh):
    sv01 = login(fresh, "sv01")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    for action in ("approve", "reject", "handover", "return"):
        r = sv01.post(f"{fresh}/api/loans/{loan_id}/{action}", timeout=settings.TIMEOUT)
        assert r.status_code == 403


def test_reject_releases_stock_def03(fresh):
    """DEF-03: từ chối phiếu phải trả lại số lượng khả dụng vào kho."""
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5, quantity=2).json()["id"]
    assert requests.get(f"{fresh}/api/items/5", timeout=settings.TIMEOUT).json()["available"] == 2

    r = staff.post(f"{fresh}/api/loans/{loan_id}/reject", timeout=settings.TIMEOUT)
    assert r.status_code == 200
    assert r.json()["status"] == "REJECTED"
    assert requests.get(f"{fresh}/api/items/5", timeout=settings.TIMEOUT).json()["available"] == 4


def test_approve_twice_returns_409_def05(fresh):
    """DEF-05: duyệt lặp phiếu đã APPROVED phải trả 409."""
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    assert staff.post(f"{fresh}/api/loans/{loan_id}/approve", timeout=settings.TIMEOUT).status_code == 200
    assert staff.post(f"{fresh}/api/loans/{loan_id}/approve", timeout=settings.TIMEOUT).status_code == 409


def test_full_lifecycle_approve_handover_return(fresh):
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5, quantity=2).json()["id"]

    assert staff.post(f"{fresh}/api/loans/{loan_id}/approve", timeout=settings.TIMEOUT).json()["status"] == "APPROVED"
    assert staff.post(f"{fresh}/api/loans/{loan_id}/handover", timeout=settings.TIMEOUT).json()["status"] == "BORROWED"
    assert sv01.post(f"{fresh}/api/loans/{loan_id}/cancel", timeout=settings.TIMEOUT).status_code == 409

    returned = staff.post(f"{fresh}/api/loans/{loan_id}/return", timeout=settings.TIMEOUT)
    assert returned.status_code == 200
    assert returned.json()["status"] == "RETURNED"
    assert returned.json()["late_fee"] == 0
    assert requests.get(f"{fresh}/api/items/5", timeout=settings.TIMEOUT).json()["available"] == 4


def test_cancel_requested_and_twice_returns_409(fresh):
    sv01 = login(fresh, "sv01")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    r1 = sv01.post(f"{fresh}/api/loans/{loan_id}/cancel", timeout=settings.TIMEOUT)
    assert r1.status_code == 200
    assert r1.json()["status"] == "CANCELLED"
    assert sv01.post(f"{fresh}/api/loans/{loan_id}/cancel", timeout=settings.TIMEOUT).status_code == 409


def test_review_invalid_transition_handover_before_approve(fresh):
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")
    loan_id = create_loan(sv01, fresh, item_id=5).json()["id"]

    assert staff.post(f"{fresh}/api/loans/{loan_id}/handover", timeout=settings.TIMEOUT).status_code == 409


def test_get_and_review_nonexistent_loan_returns_404(fresh):
    sv01 = login(fresh, "sv01")
    staff = login(fresh, "staff")

    assert sv01.get(f"{fresh}/api/loans/999", timeout=settings.TIMEOUT).status_code == 404
    assert staff.post(f"{fresh}/api/loans/999/approve", timeout=settings.TIMEOUT).status_code == 404


# ---------- 4. Rào chắn xác thực & giao thức HTTP (3 tests) ----------
def test_loans_endpoints_require_login_401(fresh):
    assert requests.get(f"{fresh}/api/loans", timeout=settings.TIMEOUT).status_code == 401
    assert requests.post(f"{fresh}/api/loans", json=valid_payload(), timeout=settings.TIMEOUT).status_code == 401
    assert requests.get(f"{fresh}/api/loans/1", timeout=settings.TIMEOUT).status_code == 401


def test_invalid_json_and_non_object_return_400(fresh):
    headers = {"Content-Type": "application/json"}
    assert requests.post(f"{fresh}/api/login", data=b"{bad", headers=headers, timeout=settings.TIMEOUT).status_code == 400
    assert requests.post(f"{fresh}/api/login", data=b"[1, 2]", headers=headers, timeout=settings.TIMEOUT).status_code == 400


def test_wrong_method_405_and_unknown_route_404(fresh):
    assert requests.delete(f"{fresh}/api/items", timeout=settings.TIMEOUT).status_code == 405
    assert requests.get(f"{fresh}/api/khong-ton-tai", timeout=settings.TIMEOUT).status_code == 404