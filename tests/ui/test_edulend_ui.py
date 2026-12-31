import pytest
from playwright.sync_api import expect


@pytest.mark.req("REQ-02")
def test_home_filter_and_rules_new_tab(page, server, fresh):
    page.goto(server)
    # Lọc dropdown theo nhóm AUDIO
    page.get_by_label("Nhóm").select_option("AUDIO")
    page.get_by_role("button", name="Tìm").click()
    expect(page.locator("[data-testid='item-card']")).to_have_count(3)

    # Mở link Quy định ở tab mới
    with page.expect_popup() as popup_info:
        page.get_by_role("link", name="Quy định").click()
    popup = popup_info.value
    popup.wait_for_load_state()
    assert popup.url != page.url


@pytest.mark.req("REQ-08")
def test_e2e_student_borrow_and_cancel_with_dialog(page, server, fresh):
    # Đăng nhập sv01
    page.goto(f"{server}/login")
    page.get_by_label("Tên đăng nhập").fill("sv01")
    page.get_by_label("Mật khẩu").fill("123456")
    page.get_by_role("button", name="Đăng nhập").click()

    # Mượn Micro không dây (NORMAL, không cần ảnh thẻ)
    page.get_by_role("link", name="Mượn Micro không dây").click()
    page.get_by_label("Mục đích").fill("Thực hành cuối kỳ môn Kiểm thử")
    page.get_by_role("button", name="Gửi yêu cầu").click()

    # Vào trang phiếu mượn của tôi và xác nhận dialog khi hủy
    page.goto(f"{server}/loans")
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Hủy").first.click()
    expect(page.locator("[data-testid='state']").first).to_contain_text("Đã hủy")