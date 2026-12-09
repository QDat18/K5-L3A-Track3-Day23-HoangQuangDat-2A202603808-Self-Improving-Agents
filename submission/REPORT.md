# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock`, model cấu hình `qwen/qwen3-coder-30b-a3b-instruct` (0 USD, 0 network calls) |
| Lý do chọn ngưỡng trước val | Giữ bộ ngưỡng chuẩn trong `PREREG.json`: `min_net_gain = 4` (+10 pp trên 40 cặp) để tránh nhiễu; `max_broken = 2` để mức tăng ròng không che giấu hồi quy; `max_protected_broken = 0` và `max_critical = 0` để bảo vệ các tác vụ trọng yếu; `max_token_increase_pct = 20` để tránh nhồi context; `require_significance = false`, `alpha = 0.10` vẫn báo p-value và CI 90%. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không (`used_example: false`, `edited_by_human: false`). Ứng viên `v1` sinh từ `submission/idea.json` qua `starter/propose.py`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | d52ce2178b09e80cf9ac4fadf6a0fe58d45b8fc8fb0cc9db74d3b66b24498e8a |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 16 / 4 / 4 / 16 |
| Hồi quy protected | 1 |
| Δpass | 0,00 pp |
| McNemar exact p | 1,0000 |
| Khoảng tin cậy 90 % | -12,50 đến 12,50 pp |
| Δtoken | 6,79 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu thêm vào cuối `system_prompt.md` (`"Check empty inputs and nonpositive size or window boundaries before slicing, and raise ValueError when the contract rejects them."`) dựa trực tiếp trên `tasks/dev/dev-chunk-50ce085b3a/issue.md` ("Reject empty input and nonpositive size", cùng `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf` thuộc cụm `chunk:edge_empty`) và `tasks/dev/dev-moving-average-67f4d2b7bd/issue.md` ("Reject a nonpositive window and a window longer than the input, including empty input", cụm `moving_average:edge_window`). |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | Quyết định **`REJECT`** (exit code `1`), giữ `ACTIVE` ở `v0`. Các ngưỡng bị vi phạm: (1) mức tăng ròng `b - c = 0 < min_net_gain (4)`; (2) số bài bị làm hỏng `c = 4 > max_broken (2)`; (3) hồi quy bài protected `c_protected = 1 > max_protected_broken (0)`. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán Δpass = `+15 pp`, thực đo = `0,00 pp` (`p = 1,0000`, CI 90% `[-12,50, +12,50]` pp) — thấp hơn dự đoán vì câu chỉ dẫn tác động ngoài nhóm `chunk` và gây 4 hồi quy. Dự đoán Δtoken = `+8 %`, thực đo = `+6,79 %` (`466,55` → `498,225` token/tác vụ), sát với dự đoán. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Có 8 cặp đổi kết quả: cải thiện (`b = 4`) gồm `val-merge-config-ab1d9cd77f` (`merge_config`), `val-normalize-name-9e8f1ddaab` (`normalize_name`), `val-parse-ts-8ddd7cdd5c` (`parse_ts`), `val-round-money-a9c0827bec` (`round_money`); bị làm hỏng (`c = 4`, gồm 1 bài protected) gồm `val-parse-ts-72cdfc2e4b` (`parse_ts`, `protected: true`), `val-parse-ts-10e8fa469a` (`parse_ts`), `val-merge-config-49cb7a0c98` (`merge_config`), `val-normalize-name-af7c3eb6af` (`normalize_name`). |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Cỡ mẫu `val` nhỏ (`n = 40`, mỗi họ lỗi chỉ 5 bài) nên khoảng tin cậy rộng (`[-12,50, +12,50]` pp). Nếu thử nhiều ứng viên rồi chọn theo điểm `val`, `val` sẽ mất tính độc lập do thiên lệch chọn lọc (winner's curse / overfit vào `val`). |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** |
| Bước tiếp theo và cách kiểm chứng | Giữ `ACTIVE = v0`. Thu hẹp thay đổi thành chỉ dẫn/skill tách biệt theo đúng nhóm `chunk` và `moving_average` (nêu rõ điều kiện theo contract của hàm để tránh ảnh hưởng `parse_ts` / `merge_config`), khóa ứng viên mới trên bản sao sạch trước khi chạy `val` theo cặp để kiểm chứng `c_protected = 0` và `b - c >= 4`, rồi đối chiếu trên tập tách biệt (`val_b` / held-out). |
