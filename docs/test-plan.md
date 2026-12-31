# Test Plan – EduLend

## 1. Mục tiêu & Phạm vi kiểm thử
Kiểm thử toàn diện 12 yêu cầu (REQ-01 đến REQ-12) của hệ thống mượn thiết bị EduLend trên 4 tầng:
- **In-Scope:** Unit test (`app/rules.py`, `app/service.py`), API test (`requests` + JSON schema + phân quyền 2 tài khoản), UI test (Playwright theo POM & Selenium dùng `WebDriverWait`), kiểm tra định dạng JSON và thời gian phản hồi (< 500 ms).
- **Out-of-Scope:** Load/Stress test, pentest chuyên sâu ngoài IDOR/input validation, kiểm thử cơ sở dữ liệu vật lý (do ứng dụng dùng `MemoryRepo`).

## 2. Đánh giá rủi ro (Risk Analysis)
| ID | Hạng mục / REQ | Mức rủi ro | Lý do & Ảnh hưởng | Biện pháp giảm thiểu |
|---|---|---|---|---|
| R-01 | Tính tiền cọc & phí trễ (REQ-05) | Rất cao (Critical) | Sai công thức dẫn đến thu sai tiền đặt cọc hoặc phí trễ của sinh viên | Thiết kế Decision Table đầy đủ, parametrize ở tầng Unit & API |
| R-02 | Giữ & nhả tồn kho (REQ-06) | Rất cao (Critical) | Phiếu đã hủy/từ chối vẫn giữ hàng gây khóa ảo hoặc mượn vượt tồn | Kiểm thử đầy đủ các trạng thái holding và read-back `available` |
| R-03 | Chuyển trạng thái phiếu (REQ-08) | Rất cao (Critical) | Duyệt phiếu đã hủy hoặc trả phiếu chưa giao làm phá vỡ nghiệp vụ | Lập State Transition Table 6×5 = 30 tổ hợp |
| R-04 | Phân quyền & IDOR (REQ-09) | Rất cao (Critical) | Sinh viên xem/hủy được phiếu của người khác, truy cập trái phép `/staff` | Test phân quyền 2 tài khoản (`sv01`, `sv02`) và `staff` |
| R-05 | Xác thực & khóa tài khoản (REQ-01) | Cao (High) | Lỗ hổng brute-force hoặc dùng lại session cũ sau khi đăng xuất | Test sai 3 lần liên tiếp → 423 và kiểm tra cookie cũ sau logout |
| R-06 | Gửi email khi mail server lỗi (REQ-10) | Cao (High) | Gửi email rác khi 409 hoặc làm hỏng nghiệp vụ duyệt khi mail lỗi | Dùng `Mock(spec=Mailer)` với `side_effect=OSError` |

## 3. Tiêu chí bắt đầu & kết thúc
- **Entry Criteria:** Đã cài đặt đủ `requirements.txt` trong `.venv`, cài Playwright Chromium, có file `.env` chứa `TEST_PASSWORD`, ứng dụng v1 chạy ổn định và `pytest` ban đầu đạt `2 passed`.
- **Exit Criteria:**
  - RTM đủ 12/12 REQ, không có dòng `CHƯA TEST`.
  - Đạt số lượng tối thiểu: ≥ 30 Unit test, ≥ 30 API test, ≥ 8 Playwright UI test, ≥ 2 Selenium test.
  - Coverage `app.rules` ≥ 95%; thực hiện ≥ 5 mutant trên v2.
  - Bản v1 chạy trên `app/` chưa sửa (CI đỏ); mọi defect đã sửa trên v2 (0 test fail, CI xanh).

## 4. Môi trường & Dữ liệu kiểm thử
- **Môi trường:** Local (Windows/macOS) & GitHub Actions (`ubuntu-latest`).
- **Tài khoản test:** `sv01` (không CLB), `sv02` (có CLB), `sv03` (test khóa tài khoản), `staff` (nhân viên duyệt/giao/nhận).
- **Dữ liệu:** Đọc mật khẩu từ biến `TEST_PASSWORD`, dữ liệu JSON cho data-driven test và `utils/factory.py`.