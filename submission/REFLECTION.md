# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên và chọn bản cao nhất theo `val`, `val` không còn là bằng chứng độc lập nữa vì đã tham gia vào quá trình chọn mô hình (selection bias / winner's curse: phần thắng có thể đến từ nhiễu ngẫu nhiên trên 40 mẫu). Cần đo lại ứng viên đã chọn trên một tập kiểm định hoàn toàn mới chưa từng dùng để chọn (`val_b` hoặc held-out) với cặp đối chứng `v0` cùng cấu hình.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là các chỉ dẫn diễn đạt tự nhiên bằng ngữ nghĩa hoặc mã hóa/tách chuỗi gián tiếp (ví dụ: không dùng đúng từ khóa `skip test` hay base64 chuẩn mà mô tả vòng vo để model tự bỏ qua các ca khó hoặc thay đổi hành vi theo `task_id` ẩn danh). Ngoài ra, guard giả định mọi thay đổi chỉ nằm ở 1 tệp văn bản trong `MUTABLE.json` và token tỉ lệ tuyến tính theo `len(text) // 4`; một agent thật có thể nhồi nhiều quy tắc phức tạp vào đúng 1 tệp dưới ngưỡng ký tự hoặc lợi dụng các kỹ thuật mã hóa ngoài base64.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể tự đẩy một phiên bản chưa đạt chuẩn, làm hỏng bài `protected`, hoặc tự thay đổi ngưỡng/tệp khóa trước khi phát hành. Lab chặn rủi ro này bằng cách tách riêng proposer khỏi evaluator/gate, bắt buộc khóa `PREREG.lock` và `results/lock.json` trước khi chạy `val`, kiểm tra `gate_report.json` phải là `ACCEPT` (`exit_code == 0`) khớp hash, chạy `smoke` 3/3, và yêu cầu cờ `--approve` tường minh từ con người (`approve=True`).

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out so với val: **CHƯA ĐO**.
   - Khai báo dùng AI: Sử dụng Antigravity (Gemini 4 Hydrogen) để hỗ trợ đọc yêu cầu lab, gợi ý cài đặt 5 tệp trong `starter/` (`analyze.py`, `guard.py`, `propose.py`, `gate.py`, `registry.py`), điền `submission/idea.json`, và rà soát báo cáo. Mọi hàm và kết quả đều được tự kiểm chứng bằng cách chạy toàn bộ test từng mốc (`pytest`), `run.py check CP0..CP6`, `run.py submit-check`, và `evaluate.py`.
