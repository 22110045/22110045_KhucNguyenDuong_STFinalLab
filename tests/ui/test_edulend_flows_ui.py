"""Playwright UI test bổ sung cho EduLend: danh mục, phân quyền trang, khóa tài khoản và dialog hủy.

Giữ nguyên 2 test sẵn có trong tests/ui/test_edulend_ui.py.
"""
from datetime import date

import pytest
import requests
from playwright.sync_api import expect

from config import settings


def is_api_login(res):
    return res.url.endswith("/api/login") and res.request.method == "POST"


def is_api_create_loan(res):
    return res.url.endswith("/api/loans") and res.request.method == "POST"


def submit_login(page, server, username, password="123456"):
    page.get_by_label("Tên đăng nhập").fill(username)
    page.get_by_label("Mật khẩu").fill(password)
    with page.expect_response(is_api_login) as resp_info:
        page.get_by_role("button", name="Đăng nhập").click()
    return resp_info.value


def login_ui(page, server, username, password="123456"):
    page.goto(f"{server}/login")
    res = submit_login(page, server, username, password)
    assert res.status == 200
    expect(page).not_to_have_url(f"{server}/login")


def borrow_micro_ui(page, purpose="Thực hành cuối kỳ môn Kiểm thử"):
    page.get_by_role("link", name="Mượn Micro không dây").click()
    page.get_by_label("Mục đích").fill(purpose)
    with page.expect_response(is_api_create_loan) as resp_info:
        page.get_by_role("button", name="Gửi yêu cầu").click()
    assert resp_info.value.status == 201


# ---------- 1. Trang chủ & lọc danh mục (3 tests) ----------
@pytest.mark.req("REQ-02")
def test_home_shows_all_7_items(page, server, fresh):
    page.goto(server)
    expect(page.locator("[data-testid='item-card']")).to_have_count(7)


@pytest.mark.req("REQ-02")
@pytest.mark.parametrize(
    "category,expected_count",
    [
        ("COMPUTER", 2),
        ("VIDEO", 2),
    ],
)
def test_home_filter_by_category(page, server, fresh, category, expected_count):
    page.goto(server)
    page.get_by_label("Nhóm").select_option(category)
    page.get_by_role("button", name="Tìm").click()
    expect(page.locator("[data-testid='item-card']")).to_have_count(expected_count)


# ---------- 2. Chuyển hướng phân quyền trang (5 tests) ----------
@pytest.mark.req("REQ-09")
@pytest.mark.parametrize("path", ["/loans", "/staff", "/items/1"])
def test_guest_redirected_to_login(page, server, fresh, path):
    page.goto(f"{server}{path}")
    expect(page).to_have_url(f"{server}/login")


@pytest.mark.req("REQ-09")
def test_student_cannot_access_staff_page(page, server, fresh):
    login_ui(page, server, "sv01")
    page.goto(f"{server}/staff")
    expect(page).to_have_url(f"{server}/")


@pytest.mark.req("REQ-09")
def test_staff_can_access_staff_page(page, server, fresh):
    login_ui(page, server, "staff")
    page.goto(f"{server}/staff")
    expect(page).to_have_url(f"{server}/staff")


# ---------- 3. Đăng nhập sai & khóa tài khoản trên UI (2 tests) ----------
@pytest.mark.req("REQ-01")
def test_login_wrong_password_keeps_guest_out(page, server, fresh):
    page.goto(f"{server}/login")
    res = submit_login(page, server, "sv01", "sai_mat_khau")
    assert res.status == 401
    expect(page).to_have_url(f"{server}/login")
    page.goto(f"{server}/loans")
    expect(page).to_have_url(f"{server}/login")


@pytest.mark.req("REQ-01")
def test_login_lockout_after_3_wrong_attempts(page, server, fresh):
    page.goto(f"{server}/login")
    for _ in range(3):
        assert submit_login(page, server, "sv03", "sai_mat_khau").status == 401
    # Lần 4 nhập đúng mật khẩu vẫn bị khóa 423 và ở lại trang login
    assert submit_login(page, server, "sv03", "123456").status == 423
    expect(page).to_have_url(f"{server}/login")


# ---------- 4. Hủy dialog & cô lập phiếu theo sinh viên (2 tests) ----------
@pytest.mark.req("REQ-08")
def test_cancel_dialog_dismiss_keeps_loan_active(page, server, fresh):
    login_ui(page, server, "sv01")
    borrow_micro_ui(page)

    page.goto(f"{server}/loans")
    state = page.locator("[data-testid='state']").first
    expect(state).to_be_visible()
    before_text = state.inner_text()

    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Hủy").first.click()

    expect(state).to_have_text(before_text)
    expect(state).not_to_contain_text("Đã hủy")
    expect(page.get_by_role("button", name="Hủy").first).to_be_visible()


@pytest.mark.req("REQ-09")
def test_student_loans_page_isolates_other_student_loans(page, server, fresh):
    # Tạo 1 phiếu của sv02 qua API (Loa kéo, item_id=6, NORMAL)
    sv02 = requests.Session()
    assert sv02.post(
        f"{server}/api/login",
        json={"username": "sv02", "password": "123456"},
        timeout=settings.TIMEOUT,
    ).status_code == 200
    assert sv02.post(
        f"{server}/api/loans",
        json={
            "item_id": 6,
            "quantity": 1,
            "date": date.today().isoformat(),
            "days": 2,
            "purpose": "Thực hành kiểm thử cô lập phiếu",
        },
        timeout=settings.TIMEOUT,
    ).status_code == 201

    # Đăng nhập sv01 và mượn Micro không dây -> trang /loans chỉ thấy đúng 1 phiếu của sv01
    login_ui(page, server, "sv01")
    borrow_micro_ui(page)
    page.goto(f"{server}/loans")
    expect(page.locator("[data-testid='state']")).to_have_count(1)
    expect(page.locator("body")).to_contain_text("Micro không dây")
    expect(page.locator("body")).not_to_contain_text("Loa kéo")