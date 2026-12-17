# DataPilot AI — Galaxy Cinema (DA301 · Đề 08 · Nhóm 7 QTKD2)

Hệ thống chỉ phục vụ **Đề 08 · Galaxy Cinema** (2024–2025, 9 cụm rạp). Dữ liệu Đề 09 đã gỡ hoàn toàn; backend trả HTTP 410 cho mọi đường dẫn của đề cũ.

## Chạy cục bộ
```
pip install -r requirements.txt
python3 server_agent_nhom7.py --port 8090
```
Mở http://localhost:8090

## Cấu trúc chính
- `index.html` — giao diện một tệp (Bước 1–7, Upload, Quality 9 lớp, BI, AI Agent, Report Studio, Admin)
- `server_agent_nhom7.py` — backend HTTP (cũng chạy trên Vercel qua `api/index.py`)
- `de08_agent_v2.py` — AI Agent Bước 5: 4 nhóm (định lượng / nghiệp vụ / kết hợp / nhạy cảm)
- `de08_ket_qua/` — SQLite `galaxy_cinema_agg.db` và artifact BG3–BG5
- `du_lieu_du_phong/` — ảnh chụp phản hồi API thật, dùng khi API lỗi; tạo lại bằng `tao_du_lieu_du_phong.py`

## AI Agent Bước 5
Mỗi phản hồi có đủ: `classification, scope_status, answer, data_scope, methodology, execution_model, sql_query, python_method, data_sources, limitations, recommendations, safety_status`. Chỉ hiển thị SQL đã thực thi thật; câu nghiệp vụ ghi rõ là kiến thức ngành chung, không phải dữ liệu xác thực.
