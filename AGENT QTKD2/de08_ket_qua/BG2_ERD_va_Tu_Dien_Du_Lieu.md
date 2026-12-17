# BG2 — BÁO CÁO KHÁM PHÁ DỮ LIỆU, MÔ HÌNH ERD & TỪ ĐIỂN DỮ LIỆU
**Mã hồ sơ:** GLX-OPS-DA-08 — *Galaxy Cinema (9 cụm rạp thí điểm, 01/01/2024 – 31/12/2025)*  
**Tổng bản ghi thô kiểm kê:** **4,971,880** dòng trên 8 bảng CSV • Kiểm định tự động ngày `2026-12-15 13:32:45`.

---

## 1. SƠ ĐỒ THỰC THỂ QUAN HỆ (ERD — MERMAID)

```mermaid
erDiagram
    CINEMAS ||--o{ SCREENS : "cinema_id (1:N)"
    CINEMAS ||--o{ SHOWTIMES : "cinema_id (1:N)"
    CINEMAS ||--o{ CONCESSIONS : "cinema_id (1:N)"
    CINEMAS ||--o{ MEMBERS : "home_cinema (1:N)"
    CINEMAS ||--o{ ONLINE_REVIEWS : "cinema_id (1:N)"
    SCREENS ||--o{ SHOWTIMES : "screen_id (1:N)"
    MOVIES ||--o{ SHOWTIMES : "movie_id (1:N)"
    SHOWTIMES ||--o{ TICKETS : "show_id (1:N)"
    MEMBERS ||--o{ TICKETS : "member_id (0..1:N)"
    TICKETS }o--o{ CONCESSIONS : "booking_id (72.99% match)"
    CINEMAS {
        string cinema_id PK
        string cinema_name
        string city
        string district
        int open_year
    }
    SCREENS {
        string screen_id PK
        string cinema_id FK
        int screen_no
        string screen_type
        int seats
    }
    MOVIES {
        string movie_id PK
        string title
        string genre
        string origin
        date release_date
        int runtime_min
        string age_rating
        string distributor
        int partner_title
    }
    SHOWTIMES {
        string show_id PK
        string cinema_id FK
        string screen_id FK
        string movie_id FK
        datetime show_start
        string format
        float base_price
        int seats_available
    }
    TICKETS {
        string ticket_id PK
        string booking_id
        string show_id FK
        datetime booking_ts
        string channel
        string ticket_type
        string seat_type
        float price_paid
        string member_id FK
    }
    CONCESSIONS {
        string concession_id PK
        string cinema_id FK
        datetime txn_ts
        string booking_id
        string purchase_channel
        string item
        int quantity
        float amount
    }
    MEMBERS {
        string member_id PK
        date join_date
        string tier
        string gender
        int birth_year
        string home_cinema FK
    }
    ONLINE_REVIEWS {
        string review_id PK
        string cinema_id FK
        date review_date
        string platform
        int rating
        string review_text
    }
```

---

## 2. BẢNG KIỂM KÊ & PROFILING 8 TỆP DỮ LIỆU GỐC

| Bảng nguồn | Số dòng thô | Số cột | Khóa chính (PK) | Trùng PK | Tổng ô thiếu (NULL) | Cột có NULL (số dòng) | Dung lượng (MB) |
|---|---:|---:|---|---:|---:|---|---:|
| `cinemas.csv` | 9 | 5 | `cinema_id` | 0 | 0 | 0 (đầy đủ 100%) | 0.000 |
| `screens.csv` | 46 | 5 | `screen_id` | 0 | 0 | 0 (đầy đủ 100%) | 0.001 |
| `movies.csv` | 237 | 9 | `movie_id` | 0 | 0 | 0 (đầy đủ 100%) | 0.019 |
| `showtimes.csv` | 219,017 | 8 | `show_id` | 0 | 0 | 0 (đầy đủ 100%) | 12.701 |
| `tickets.csv` | 3,884,198 | 9 | `ticket_id` | 5,000 | 2,331,252 | `member_id` (2,331,252) | 342.888 |
| `concessions.csv` | 675,756 | 8 | `concession_id` | 0 | 182,492 | `booking_id` (182,492) | 53.392 |
| `members.csv` | 160,000 | 6 | `member_id` | 0 | 0 | 0 (đầy đủ 100%) | 6.650 |
| `online_reviews.csv` | 32,617 | 6 | `review_id` | 0 | 0 | 0 (đầy đủ 100%) | 2.768 |

---

## 3. KIỂM ĐỊNH TOÀN VẸN KHÓA NGOẠI (FK) & TỶ LỆ NỐI BẢNG

| Quan hệ khóa ngoại (FK → PK) | Số dòng kiểm tra | Dòng mồ côi (Orphan) | Tỷ lệ khớp (%) | Trạng thái |
|---|---:|---:|---:|---|
| `showtimes.cinema_id → cinemas.cinema_id` | 219,017 | 0 | 100.0000% | **PASS (100%)** |
| `showtimes.screen_id → screens.screen_id` | 219,017 | 0 | 100.0000% | **PASS (100%)** |
| `showtimes.movie_id → movies.movie_id` | 219,017 | 0 | 100.0000% | **PASS (100%)** |
| `screens.cinema_id → cinemas.cinema_id` | 46 | 0 | 100.0000% | **PASS (100%)** |
| `tickets.show_id → showtimes.show_id` | 3,884,198 | 0 | 100.0000% | **PASS (100%)** |
| `tickets.member_id (non-null) → members.member_id` | 1,552,946 | 0 | 100.0000% | **PASS (100%)** |
| `concessions.cinema_id → cinemas.cinema_id` | 675,756 | 0 | 100.0000% | **PASS (100%)** |
| `concessions.booking_id (non-null) → tickets.booking_id` | 493,264 | 0 | 100.0000% | **PASS (100%)** |
| `members.home_cinema → cinemas.cinema_id` | 160,000 | 0 | 100.0000% | **PASS (100%)** |
| `online_reviews.cinema_id → cinemas.cinema_id` | 32,617 | 0 | 100.0000% | **PASS (100%)** |

### Tỷ lệ nối nghiệp vụ trọng yếu (Join Coverage Audit)
- **`tickets` → `showtimes` (`show_id`):** **100.00%** (0 vé mồ côi).
- **`tickets` có gắn `member_id`:** **39.98%** (phần còn lại là khách vãng lai không đăng nhập thành viên).
- **`concessions` nối trực tiếp tới `tickets` qua `booking_id`:** **72.99%** số giao dịch (**73.00%** doanh thu bắp nước sạch). Phần còn lại (~27,01%) là giao dịch mua bắp nước tại quầy không quét vé — **KHÔNG được phân bổ mù**, phải báo cáo tách bạch kèm phân tích độ nhạy ở BG3 và Q5/Q6.
- **Kiểm tra vượt sức chứa phòng (`tickets_sold > seats_clean`):** **0** suất sau khi khôi phục 472 suất lỗi sức chứa (ERR-01) và khử 5.000 vé trùng (ERR-02).

---

## 4. PHÁT HIỆN QUAN TRỌNG: LỊCH CHIẾU CHỒNG LẤN TRONG CÙNG PHÒNG (OVERLAP AUDIT)

Kiểm tra khoảng cách thời gian vật lý giữa suất chiếu liên tiếp trong cùng một phòng (`gap_min = show_start_next - (show_start_prev + runtime_min)`) trên toàn bộ **219,017** suất chiếu gốc:
- **Số suất chồng lấn cứng (`gap_min < 0 phút`):** **26,172 suất** (ngắn nhất: **-20.0 phút**).
- **Số suất nghỉ quá gấp (`0 ≤ gap_min < 15 phút`):** **30,587 suất** (không đủ 20–25 phút dọn vệ sinh phòng chiếu).
- **Trung vị thời gian nghỉ cùng ngày:** **30.0 phút**.
- **Nguyên nhân gốc rễ xác nhận từ dữ liệu thô:** Hệ thống lập lịch cũ áp khung giờ cứng cách nhau đều **135 phút** (VD: `09:00 → 11:15 → 13:30 → 15:45`) bất kể thời lượng phim (`runtime_min` lên tới 140 phút → gây chồng lấn `-5 phút` ở suất kế tiếp!). Đây là căn cứ trực tiếp buộc **Lịch chiếu tối ưu BG4 (C02)** phải kiểm định cứng ràng buộc **0 chồng lấn & khoảng nghỉ ≥ 25 phút**.

| Suất sau (`show_id`) | Suất trước | Phòng | Giờ bắt đầu | Thời lượng phim (phút) | Khoảng cách thực (phút) |
|---|---|---|---|---:|---:|
| `SH0000002` | `SH0000001` | `C01-S1` | 2024-01-01 11:15 | 95 | **-5.0** |
| `SH0000324` | `SH0000323` | `C01-S1` | 2024-01-02 13:30 | 95 | **-5.0** |
| `SH0000616` | `SH0000615` | `C01-S1` | 2024-01-03 11:15 | 140 | **-5.0** |
| `SH0000617` | `SH0000616` | `C01-S1` | 2024-01-03 13:30 | 140 | **-5.0** |
| `SH0000618` | `SH0000617` | `C01-S1` | 2024-01-03 15:45 | 140 | **-5.0** |

---

## 5. TỪ ĐIỂN DỮ LIỆU CHI TIẾT 8 BẢNG (DATA DICTIONARY)

### Bảng `cinemas.csv` (9 dòng × 5 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `cinema_id` | `object` | 0 | Mã định danh cụm rạp (C01–C09) |
| `cinema_name` | `object` | 0 | Tên cụm rạp Galaxy Cinema |
| `city` | `object` | 0 | Thành phố/Tỉnh (TP.HCM, Hà Nội, Đà Nẵng, Đồng Nai, Cần Thơ) |
| `district` | `object` | 0 | Quận/Huyện tọa lạc |
| `open_year` | `int64` | 0 | Năm khai trương rạp (2009–2019) |

### Bảng `screens.csv` (46 dòng × 5 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `screen_id` | `object` | 0 | Mã định danh phòng chiếu (VD: C02-S1) |
| `cinema_id` | `object` | 0 | Mã định danh cụm rạp (C01–C09) |
| `screen_no` | `int64` | 0 | Số thứ tự phòng trong cụm rạp |
| `screen_type` | `object` | 0 | Loại phòng (2D, 3D, Màn hình lớn) |
| `seats` | `int64` | 0 | Sức chứa vật lý chuẩn của phòng (90–300 ghế) |

### Bảng `movies.csv` (237 dòng × 9 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `movie_id` | `object` | 0 | Mã định danh phim (237 phim) |
| `title` | `object` | 0 | Tên phim (đã chuẩn hóa mã định danh nghiên cứu) |
| `genre` | `object` | 0 | Thể loại phim (7 thể loại: Hành động, Hoạt hình, Kinh dị, Tâm lý – gia đình, Tình cảm, Hài, KHVT) |
| `origin` | `object` | 0 | Xuất xứ phim (Việt Nam, Mỹ, Hàn Quốc, Nhật Bản...) |
| `release_date` | `object` | 0 | Ngày khởi chiếu chính thức (dùng tính tuổi phim movie_age_days) |
| `runtime_min` | `int64` | 0 | Thời lượng chiếu phim (phút) — dùng kiểm định ràng buộc không chồng lấn |
| `age_rating` | `object` | 0 | Phân loại độ tuổi (P, K, T13, T16, T18) |
| `distributor` | `object` | 0 | Nhà phát hành phim |
| `partner_title` | `int64` | 0 | Cờ phim thỏa thuận đối tác (1 = ưu tiên cam kết lịch chiếu; 0 = phim thường) |

### Bảng `showtimes.csv` (219,017 dòng × 8 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `show_id` | `object` | 0 | Mã định danh duy nhất của suất chiếu (219.017 suất) |
| `cinema_id` | `object` | 0 | Mã định danh cụm rạp (C01–C09) |
| `screen_id` | `object` | 0 | Mã định danh phòng chiếu (VD: C02-S1) |
| `movie_id` | `object` | 0 | Mã định danh phim (237 phim) |
| `show_start` | `object` | 0 | Thời điểm bắt đầu suất chiếu (YYYY-MM-DD HH:MM) |
| `format` | `object` | 0 | Định dạng chiếu (2D, 3D...) |
| `base_price` | `int64` | 0 | Giá vé niêm yết cơ sở (VNĐ) |
| `seats_available` | `int64` | 0 | Số ghế mở bán ghi nhận tại POS (472 dòng <= 0 cần khôi phục từ screens.seats) |

### Bảng `tickets.csv` (3,884,198 dòng × 9 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `ticket_id` | `object` | 0 | Mã vé duy nhất (có 5.000 dòng trùng trong file thô cần khử) |
| `booking_id` | `object` | 0 | Mã đơn đặt vé — khóa nối sang concessions.booking_id |
| `show_id` | `object` | 0 | Mã định danh duy nhất của suất chiếu (219.017 suất) |
| `booking_ts` | `object` | 0 | Thời điểm đặt vé (lẫn 465.471 dòng DD/MM/YYYY cần chuẩn hóa ISO) |
| `channel` | `object` | 0 | Kênh mua vé (chuẩn hóa về 4 kênh: Quầy, Ứng dụng, Website, Ví điện tử đối tác) |
| `ticket_type` | `object` | 0 | Loại vé (Người lớn, HSSV, Vé mời...) |
| `seat_type` | `object` | 0 | Loại ghế (Thường, VIP, Đôi) |
| `price_paid` | `int64` | 0 | Giá thực thu trên vé (VNĐ; 7.856 vé 0đ cần gắn cờ tách khi tính ASP) |
| `member_id` | `object` | 2,331,252 | Mã thành viên ẩn danh (không chứa PII, có thể NULL với khách vãng lai) |

### Bảng `concessions.csv` (675,756 dòng × 8 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `concession_id` | `object` | 0 | Mã giao dịch bắp nước (675.756 dòng) |
| `cinema_id` | `object` | 0 | Mã định danh cụm rạp (C01–C09) |
| `txn_ts` | `object` | 0 | Thời điểm giao dịch bắp nước |
| `booking_id` | `object` | 182,492 | Mã đơn đặt vé — khóa nối sang concessions.booking_id |
| `purchase_channel` | `object` | 0 | Kênh mua bắp nước (Quầy bắp nước / Đặt kèm online) |
| `item` | `object` | 0 | Tên mặt hàng/Combo bắp nước |
| `quantity` | `int64` | 0 | Số lượng mua |
| `amount` | `int64` | 0 | Số tiền thanh toán (VNĐ; 1.401 dòng bị nhân 1.000× cần chia 1.000) |

### Bảng `members.csv` (160,000 dòng × 6 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `member_id` | `object` | 0 | Mã thành viên ẩn danh (không chứa PII, có thể NULL với khách vãng lai) |
| `join_date` | `object` | 0 | Ngày đăng ký thành viên |
| `tier` | `object` | 0 | Hạng thành viên (ẩn danh) |
| `gender` | `object` | 0 | Giới tính (ẩn danh) |
| `birth_year` | `int64` | 0 | Năm sinh (1.545 dòng <1920 hoặc >2020 chuyển NULL) |
| `home_cinema` | `object` | 0 | Rạp thường xuyên của thành viên (FK → cinemas) |

### Bảng `online_reviews.csv` (32,617 dòng × 6 cột)
| Tên cột | Kiểu dữ liệu thô | Số NULL | Mô tả nghiệp vụ & Quy chuẩn kiểm soát |
|---|---|---:|---|
| `review_id` | `object` | 0 | Mã đánh giá trực tuyến (32.617 dòng, ẩn danh người viết) |
| `cinema_id` | `object` | 0 | Mã định danh cụm rạp (C01–C09) |
| `review_date` | `object` | 0 | Ngày đăng đánh giá (YYYY-MM-DD) |
| `platform` | `object` | 0 | Nền tảng đánh giá (Google Maps, Fanpage, Ứng dụng) |
| `rating` | `int64` | 0 | Số sao đánh giá (1–5 sao) |
| `review_text` | `object` | 0 | Nội dung nhận xét tiếng Việt (dùng phân loại 7 chủ đề nghiệp vụ) |
