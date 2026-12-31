# Defect Report – EduLend v1

## DEF-01 TODO: tiêu đề ngắn, nói rõ sai cái gì

# Defect Report — EduLend v1

| ID | REQ | Mức độ | Mô tả lỗi | Test phát hiện | Kết quả thực tế (v1) | Kết quả mong đợi |
| --- | --- | --- | --- | --- | --- | --- |
| DEF-01 | REQ-05 | Critical | Phí trả trễ không áp dụng trần tối đa 500.000đ/phiếu | `test_late_fee[HIGH-3-10-False-500000]` | Trả về `900000` | Trả về `500000` |
| DEF-02 | REQ-02 | Low | Tìm kiếm phân biệt chữ hoa/thường và khoảng trắng thừa | `test_match_name[laptop-True]`, `test_match_name[  laptop  -True]` | Trả về `False` | Trả về `True` |
| DEF-03 | REQ-06 | Critical | Phiếu bị từ chối (`REJECTED`) vẫn giữ tồn kho thiết bị | `test_rejected_releases_stock` | `available == 0` | `available == 1` |
| DEF-04 | REQ-07 | High | Lỗi off-by-one (`>= MAX_ITEMS`) chặn sinh viên giữ đúng 3 thiết bị | `test_max_3_items_boundary` | Báo `AppError(409): Mỗi sinh viên giữ tối đa 3 thiết bị` | Tạo phiếu `REQUESTED` thành công |
| DEF-05 | REQ-10 | High | Gửi email thông báo trước khi kiểm tra lỗi nghiệp vụ 409 | Kiểm tra lại trong `app/service.py` (cần bổ sung test gọi thao tác 409 ở nhánh gửi mail) | Chưa bị test hiện tại bắt (REQ-10 đang hiện ĐẠT) | Không gọi `mailer.send()` khi phát sinh lỗi 409 |
| DEF-06 | REQ-09 | Critical | Lỗ hổng IDOR: sinh viên xem được phiếu mượn của người khác | `test_student_cannot_view_or_cancel_other_loan` | `GET /api/loans/{id}` trả `200` | Trả về `403` |