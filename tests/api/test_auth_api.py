import pytest


# Ví dụ mẫu: giữ lại, rồi viết tiếp các test của em
@pytest.mark.smoke
@pytest.mark.req("REQ-01")
def test_positive_login(guest):
    res = guest.login("sv01")
    assert res.status_code == 200
    assert res.json()["role"] == "STUDENT"
from datetime import date
import os
import pytest
import requests

from app.server import reset

TODAY = date.today().isoformat()
PASSWORD = os.getenv("TEST_PASSWORD", "123456")


def login(server, username, password=PASSWORD):
    s = requests.Session()
    r = s.post(f"{server}/api/login", json={"username": username, "password": password})
    return s, r


def loan_payload(item_id=5, quantity=1, days=3, day=TODAY, purpose="Thực hành cuối kỳ môn Kiểm thử"):
    return {"item_id": item_id, "quantity": quantity, "date": day, "days": days, "purpose": purpose}


# --- REQ-01: Đăng nhập, khóa tài khoản, đăng xuất ---
@pytest.mark.req("REQ-01")
def test_login_success_and_logout(server, fresh):
    # Arrange & Act
    s, r = login(server, "sv01")
    # Assert (5 lớp: status, header, schema, value, state)
    assert r.status_code == 200
    assert "application/json" in r.headers["Content-Type"]
    assert "session=" in r.headers.get("Set-Cookie", "")
    data = r.json()
    assert data["username"] == "sv01" and data["role"] == "STUDENT" and data["club"] is False
    # Logout rồi dùng lại cookie cũ phải 401
    old_cookie = s.cookies.get("session")
    assert s.post(f"{server}/api/logout").status_code == 200
    r2 = requests.get(f"{server}/api/loans", cookies={"session": old_cookie})
    assert r2.status_code == 401


@pytest.mark.req("REQ-01")
def test_login_wrong_password_3_times_locks_account(server, fresh):
    for _ in range(3):
        _, r = login(server, "sv03", "sai_mat_khau")
        assert r.status_code == 401
    # Lần thứ 4 dù nhập đúng vẫn bị 423
    _, r4 = login(server, "sv03", PASSWORD)
    assert r4.status_code == 423


# --- REQ-02 & REQ-03: Danh sách & chi tiết thiết bị ---
@pytest.mark.req("REQ-02")
def test_items_filter_and_invalid_category(server, fresh):
    r_bad = requests.get(f"{server}/api/items", params={"category": "UNKNOWN"})
    assert r_bad.status_code == 422
    assert "category" in r_bad.json().get("fields", {})

    r_ok = requests.get(f"{server}/api/items", params={"category": "AUDIO", "available": 1})
    assert r_ok.status_code == 200
    assert all(i["category"] == "AUDIO" and i["available"] > 0 for i in r_ok.json()["items"])


@pytest.mark.req("REQ-03")
def test_item_detail_and_404(server, fresh):
    r = requests.get(f"{server}/api/items/1")
    assert r.status_code == 200 and r.json()["name"] == "Laptop Dell"
    r404 = requests.get(f"{server}/api/items/999")
    assert r404.status_code == 404


# --- REQ-04, REQ-05, REQ-06: Tạo phiếu mượn đủ 5 lớp assertion ---
@pytest.mark.req("REQ-04")
def test_create_loan_5_layers(server, fresh):
    # Arrange
    s, _ = login(server, "sv01")
    # Act
    r = s.post(f"{server}/api/loans", json=loan_payload(item_id=5, quantity=1, days=3))
    # Assert: 1. Status, 2. Header, 3. Schema, 4. Business value, 5. Read-back
    assert r.status_code == 201
    assert "application/json" in r.headers["Content-Type"]
    assert "Location" in r.headers
    body = r.json()
    for key in ("id", "item_id", "user", "quantity", "deposit", "status"):
        assert key in body
    assert body["status"] == "REQUESTED" and body["deposit"] == 100_000
    r_get = s.get(f"{server}{r.headers['Location']}")
    assert r_get.status_code == 200 and r_get.json()["id"] == body["id"]


# --- REQ-09: Phân quyền bằng hai tài khoản (IDOR) ---
@pytest.mark.req("REQ-09")
def test_student_cannot_view_or_cancel_other_loan(server, fresh):
    sv01, _ = login(server, "sv01")
    sv02, _ = login(server, "sv02")
    loan_id = sv01.post(f"{server}/api/loans", json=loan_payload()).json()["id"]

    # sv02 xem phiếu của sv01 -> phải 403 (sẽ đỏ ở v1 -> DEF-06)
    assert sv02.get(f"{server}/api/loans/{loan_id}").status_code == 403
    # sv02 hủy phiếu của sv01 -> phải 403
    assert sv02.post(f"{server}/api/loans/{loan_id}/cancel").status_code == 403


@pytest.mark.req("REQ-09")
def test_role_authorization(server, fresh):
    # Chưa đăng nhập -> 401
    assert requests.get(f"{server}/api/loans").status_code == 401
    # STAFF không được tạo phiếu mượn -> 403
    staff, _ = login(server, "staff")
    assert staff.post(f"{server}/api/loans", json=loan_payload()).status_code == 403


# --- REQ-12: JSON lỗi luôn trả 4xx ---
@pytest.mark.req("REQ-12")
@pytest.mark.parametrize("raw_body", ["{not-json", "[1, 2, 3]", '"string"'])
def test_invalid_json_returns_4xx(server, fresh, raw_body):
    sv01, _ = login(server, "sv01")
    r = sv01.post(f"{server}/api/loans", data=raw_body, headers={"Content-Type": "application/json"})
    assert 400 <= r.status_code < 500
    assert "application/json" in r.headers["Content-Type"]
   


@pytest.mark.req("REQ-11")
def test_high_value_item_requires_valid_photo(server, fresh):
    sv01, _ = login(server, "sv01")
    # Mượn Laptop Dell (id=1, mức HIGH) nhưng không gửi ảnh thẻ -> phải trả 422 trường photo
    r = sv01.post(f"{server}/api/loans", json=loan_payload(item_id=1, quantity=1))
    assert r.status_code == 422
    assert "photo" in r.json().get("fields", {})
