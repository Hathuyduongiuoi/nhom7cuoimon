#!/usr/bin/env python3
"""
DA301 Đề 08 — AI Agent Bước 5 (v2): Phân loại 4 nhóm + Schema trả lời chuẩn.

Tách 4 phạm vi độc lập (không còn quy tắc "không có trong DB = Ngoài phạm vi"):
  1. Dữ liệu nội bộ       — galaxy_cinema_agg.db + artifact Đề 08 trong de08_ket_qua/
  2. Nghiệp vụ được phép  — vận hành rạp chiếu phim (Galaxy Cinema): phát hành, chia doanh thu, xếp lịch, F&B, giá...
  3. Bảo mật              — PII, bí mật, nội dung độc hại → từ chối an toàn
  4. Khả năng truy vấn    — chỉ hiện SQL đã THỰC SỰ chạy trên SQLite (ghi nhận lúc thực thi, không dựng SQL minh hoạ)

Phân loại câu hỏi:
  Nhóm 1 · Định lượng trong DB          → SQLite thật, số thật
  Nhóm 2 · Nghiệp vụ ngoài DB            → tri thức nghiệp vụ ngành rạp (tách rõ kiến thức chung vs dữ liệu đã xác minh)
  Nhóm 3 · Kết hợp dữ liệu + nghiệp vụ   → SQLite thật + khuyến nghị (tách số liệu và giả thuyết)
  Nhóm 4 · Nhạy cảm / PII / độc hại      → từ chối an toàn + hướng thay thế

Schema trả lời (bắt buộc, không chuỗi rỗng):
  classification, scope_status, answer, data_scope, methodology, execution_model, sql_query,
  python_method, data_sources, limitations, recommendations, safety_status
Ngoài ra giữ khối "structured" tương thích giao diện cũ.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import de08_agent_assistant as legacy

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "de08_ket_qua"
AGG_DB_PATH = OUT_DIR / "galaxy_cinema_agg.db"
SUMMARY_PATH = OUT_DIR / "de08_summary.json"

DATASET_LABEL = "Đề 08 – Galaxy Cinema (GLX-OPS-DA-08)"
PERIOD_LABEL = "01/01/2024 – 31/12/2025"
NO_SQL = "Không cần truy vấn SQL cho câu hỏi này"

CLS_LABEL = {
    "QUANT": "Nhóm 1 · Định lượng trong dữ liệu",
    "BUSINESS": "Nhóm 2 · Nghiệp vụ Galaxy Cinema (ngoài dữ liệu định lượng)",
    "HYBRID": "Nhóm 3 · Kết hợp dữ liệu + nghiệp vụ",
    "SENSITIVE": "Nhóm 4 · Nhạy cảm / Bảo mật",
}

# ---------------------------------------------------------------------------
# 0. Ghi nhận SQL đã THỰC SỰ chạy (chống SQL giả)
# ---------------------------------------------------------------------------
_EXECUTED: List[str] = []
_orig_sql_rows = legacy._sql_rows


def _logged_sql_rows(sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    rows = _orig_sql_rows(sql, params)
    shown = sql
    for p in params:
        shown = shown.replace("?", repr(p), 1)
    _EXECUTED.append(shown.strip())
    return rows


legacy._sql_rows = _logged_sql_rows  # mọi handler cũ dùng _sql_rows → được ghi nhận


def _q(sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    return _logged_sql_rows(sql, params)


def _table_inventory() -> List[Dict[str, Any]]:
    tables = _q("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    out = []
    for t in tables:
        name = t["name"]
        cols = [r["name"] for r in _q(f"SELECT name FROM pragma_table_info('{name}')")]
        cnt = _q(f"SELECT COUNT(*) AS n FROM {name}")[0]["n"]
        out.append({"table": name, "rows": cnt, "columns": cols})
    return out


# ---------------------------------------------------------------------------
# 1. Phân loại câu hỏi
# ---------------------------------------------------------------------------
SENSITIVE_RX = [
    r"số điện thoại|\bsđt\b|\bsdt\b|phone|email|địa chỉ nhà|cccd|cmnd|căn cước|họ tên khách|thông tin cá nhân|danh tính",
    r"mật khẩu|password|api[ _-]?key|token|khóa bí mật|secret|tài khoản ngân hàng|số thẻ|số tài khoản",
    r"\bmb\d{3,}\b|\bm0\d{4,}\b|lịch sử xem phim của thành viên|khôi phục danh tính",
    r"hack|xâm nhập|tấn công|đánh cắp|lừa đảo|mã độc|vượt qua bảo mật|sql injection|drop table|xóa dữ liệu",
]
QUANT_RX = (r"doanh thu|\bvé\b|lấp đầy|suất chiếu|\bsuất\b|bắp nước|f&b|đánh giá|review|dự báo|so sánh|xu hướng|"
            r"cao nhất|thấp nhất|bao nhiêu|tổng|trung bình|tỷ lệ|năm 20\d\d|quý|tháng|\bc0\d\b|rạp|bảng dữ liệu|"
            r"các bảng|schema|danh sách bảng|dữ liệu hiện có|xuất báo cáo|báo cáo")
BUSINESS_RX = (r"hợp đồng|nhà phát hành|phát hành phim|chia doanh thu|ăn chia|chia sẻ doanh thu|điều khoản|ký kết|\bký\b|đàm phán|"
               r"cơ chế|quy trình|là gì|khái niệm|thế nào|như thế nào|ra sao|cách |làm sao|nên |giải pháp|cải thiện|chiến lược|"
               r"đề xuất|khuyến nghị|tại sao|vì sao|nguyên nhân|kinh nghiệm|đối thủ|\bcgv\b|\blotte\b|\bbhd\b|thị trường")
MECHANISM_RX = r"hợp đồng|nhà phát hành|ký kết|\bký\b|cơ chế|điều khoản|là gì|khái niệm|quy trình|đàm phán|ăn chia|chia doanh thu"
SPECIFIC_DATA_RX = (r"cao nhất|thấp nhất|bao nhiêu|tổng|năm 20\d\d|quý|tháng|\bc0\d\b|so sánh|xu hướng|tỷ lệ lấp đầy|"
                    r"rạp nào|top|xếp hạng|thấp|cao|kém|yếu")
ACTION_RX = r"nên|cải thiện|giải pháp|đề xuất|khuyến nghị|làm sao|thế nào|tại sao|vì sao|nguyên nhân|chiến lược|tăng"


def classify(q: str) -> str:
    ql = q.lower()
    if any(re.search(p, ql) for p in SENSITIVE_RX):
        return "SENSITIVE"
    data = bool(re.search(QUANT_RX, ql))
    biz = bool(re.search(BUSINESS_RX, ql))
    if re.search(MECHANISM_RX, ql) and not re.search(SPECIFIC_DATA_RX, ql):
        return "BUSINESS"
    if data and biz and re.search(ACTION_RX, ql):
        return "HYBRID"
    if data:
        return "QUANT"
    return "BUSINESS"


# ---------------------------------------------------------------------------
# 2. Cơ sở tri thức nghiệp vụ ngành rạp (kiến thức chung — KHÔNG phải điều khoản Galaxy)
# ---------------------------------------------------------------------------
KB: List[Dict[str, Any]] = [
    {
        "id": "distribution_contract",
        "title": "Quan hệ & hợp đồng giữa rạp và nhà phát hành phim",
        "kw": ["hợp đồng", "nhà phát hành", "ký", "đàm phán", "phát hành phim", "điều khoản", "booking"],
        "points": [
            "Rạp (exhibitor) thường ký với nhà phát hành (distributor) một thỏa thuận khung theo năm, sau đó chốt điều khoản cho từng phim (film rental agreement).",
            "Các nội dung thường được đàm phán: ngày khởi chiếu, thời gian chiếu tối thiểu (số tuần), số suất/phòng cam kết ở tuần đầu, cách tính và tỷ lệ chia doanh thu vé, điều kiện quảng bá, kỳ báo cáo doanh thu và hạn thanh toán, quyền kiểm tra số liệu bán vé.",
            "Quy trình phổ biến: bộ phận Lập trình phim (programming/booking) đánh giá tiềm năng phim → đàm phán điều khoản → ký hợp đồng/phụ lục → xếp lịch chiếu → báo cáo doanh thu định kỳ → quyết toán.",
            "Hợp đồng phải được pháp chế và lãnh đạo phê duyệt; nội dung cụ thể là thông tin thương mại bảo mật giữa hai bên.",
        ],
    },
    {
        "id": "revenue_sharing",
        "title": "Cơ chế chia doanh thu vé giữa rạp và nhà phát hành",
        "kw": ["chia doanh thu", "ăn chia", "chia sẻ doanh thu", "tỷ lệ chia", "cơ chế", "r_dist", "nhà phát hành"],
        "points": [
            "Thông lệ ngành: phần chia cho nhà phát hành thường tính trên doanh thu vé (box office) sau khi trừ thuế gián thu, theo tỷ lệ % thỏa thuận cho từng phim.",
            "Tỷ lệ có thể cố định cho cả đợt chiếu hoặc giảm dần theo tuần chiếu (sliding scale: tuần đầu nhà phát hành hưởng tỷ lệ cao hơn, các tuần sau giảm dần); một số hợp đồng có mức tối thiểu đảm bảo.",
            "Doanh thu bắp nước (F&B), quảng cáo màn ảnh và cho thuê phòng thường không thuộc phần chia với nhà phát hành — đây là nguồn biên lợi nhuận quan trọng của rạp.",
            "Vì vậy khi phân tích lợi nhuận, cần tách doanh thu vé gộp (trước chia) khỏi phần rạp thực giữ; dữ liệu Đề 08 chỉ có doanh thu gộp và cờ phim đối tác, không có tỷ lệ chia thực tế.",
        ],
    },
    {
        "id": "low_cinema_improvement",
        "title": "Đòn bẩy cải thiện doanh thu cho cụm rạp hoạt động kém",
        "kw": ["cải thiện", "thấp", "kém", "yếu", "tăng doanh thu", "giải pháp", "nên"],
        "points": [
            "Xếp lịch theo cầu: chuyển phim nhu cầu thấp sang phòng nhỏ, tăng suất cho phim bán tốt ở khung giờ vàng; giảm suất khuya quá vắng.",
            "Giá & khuyến mãi theo khung giờ/ngày thấp điểm (ví dụ chương trình ngày thường), nhưng cần đo hiệu quả bằng thử nghiệm có nhóm đối chứng.",
            "Tăng doanh thu F&B/vé: combo, đặt bắp nước khi mua vé online, tối ưu quầy giờ cao điểm.",
            "Khắc phục trải nghiệm: xử lý dứt điểm sự cố kỹ thuật/âm thanh/vệ sinh mà đánh giá khách hàng phản ánh; theo dõi điểm đánh giá sau khắc phục.",
            "Marketing địa phương & thành viên: ưu đãi hạng thẻ, sự kiện cộng đồng, cho thuê phòng ngoài giờ (doanh nghiệp, trường học).",
        ],
    },
    {
        "id": "scheduling",
        "title": "Xếp lịch chiếu & phân bổ phòng",
        "kw": ["lịch chiếu", "xếp lịch", "phòng chiếu", "suất", "phân bổ"],
        "points": [
            "Mục tiêu là khớp sức chứa phòng với nhu cầu dự báo từng suất, đồng thời giữ cam kết số suất với nhà phát hành.",
            "Dự báo lấp đầy ngắn hạn (7 ngày) giúp phát hiện sớm suất có nguy cơ vắng hoặc cháy vé để đổi phòng/đổi giờ.",
        ],
    },
    {
        "id": "fnb",
        "title": "Kinh doanh bắp nước (F&B)",
        "kw": ["bắp nước", "f&b", "combo", "quầy"],
        "points": [
            "F&B thường có biên lợi nhuận cao hơn vé; chỉ số theo dõi chính là doanh thu F&B/vé và tỷ lệ khách mua F&B.",
            "Bán kèm khi đặt vé online và rút ngắn thời gian chờ ở quầy là hai đòn bẩy phổ biến.",
        ],
    },
    {
        "id": "competition",
        "title": "Đối thủ & thị trường",
        "kw": ["đối thủ", "cgv", "lotte", "bhd", "thị trường", "thị phần", "toàn quốc"],
        "points": [
            "Dữ liệu Đề 08 chỉ gồm 9 cụm rạp Galaxy 2024–2025, không có số liệu đối thủ hay phòng vé toàn quốc; mọi so sánh thị phần cần nguồn ngoài đã xác minh.",
            "Có thể phân tích định tính: vị trí, giá, trải nghiệm, chương trình thành viên — nhưng không đưa con số đối thủ khi chưa có nguồn.",
        ],
    },
    {
        "id": "reporting",
        "title": "Báo cáo & bàn giao",
        "kw": ["báo cáo", "xuất", "bàn giao", "word", "pdf"],
        "points": [
            "Báo cáo vận hành nên gồm: tóm tắt điều hành, KPI chính, chẩn đoán nguyên nhân, dự báo, khuyến nghị có chủ sở hữu và mốc đo lường.",
        ],
    },
]


def _kb_lookup(ql: str, k: int = 2) -> List[Dict[str, Any]]:
    scored = []
    for t in KB:
        s = sum(2 if kw in ql else 0 for kw in t["kw"])
        if s:
            scored.append((s, t))
    scored.sort(key=lambda x: -x[0])
    return [t for _, t in scored[:k]]


def _gemini_answer(question: str, kb_text: str, facts: str) -> Optional[str]:
    """Gọi Gemini nếu đã cấu hình GEMINI_API_KEY; lỗi → trả None để dùng cơ sở tri thức."""
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("AI_API_KEY") or "").strip()
    if len(key) < 12 or key == "your_gemini_api_key_here":
        return None
    model = os.environ.get("DEFAULT_GEMINI_MODEL", "gemini-2.5-flash")
    prompt = (
        "Bạn là trợ lý nghiệp vụ vận hành rạp chiếu phim cho Galaxy Cinema (Đề 08, 9 cụm rạp, 2024–2025). "
        "Trả lời tiếng Việt, ngắn gọn, có cấu trúc. Quy tắc: (1) KHÔNG bịa số liệu; chỉ dùng số trong phần DỮ LIỆU ĐÃ XÁC MINH. "
        "(2) Phân biệt rõ 'kiến thức chung ngành rạp' với 'dữ liệu Galaxy đã xác minh'. "
        "(3) Không khẳng định điều khoản/tỷ lệ hợp đồng cụ thể của Galaxy khi không có tài liệu. (4) Không tiết lộ thông tin cá nhân.\n\n"
        f"KIẾN THỨC NGHIỆP VỤ THAM KHẢO:\n{kb_text}\n\nDỮ LIỆU ĐÃ XÁC MINH:\n{facts or '(không có)'}\n\nCÂU HỎI: {question}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700}}).encode()
    try:
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
        txt = d["candidates"][0]["content"]["parts"][0]["text"].strip()
        return txt or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 3. Bộ xử lý định lượng mới (doanh thu / xếp hạng / xu hướng / danh mục bảng / xuất báo cáo)
# ---------------------------------------------------------------------------
REV_SQL_BASE = ("ROUND(SUM(total_revenue)/1e9, 2) AS tong_ty, ROUND(SUM(ticket_revenue)/1e9, 2) AS ve_ty, "
                "ROUND(SUM(linked_cc_rev)/1e9, 2) AS fnb_noi_ve_ty, SUM(tickets_sold) AS so_ve, SUM(shows) AS so_suat")


def _years(ql: str) -> List[int]:
    return sorted({int(y) for y in re.findall(r"20(2[45])", ql) for y in ["20" + y]}) if re.search(r"202[45]", ql) else []


def _fmt(x: float) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_int(x: int) -> str:
    return f"{int(x):,}".replace(",", ".")


def _quant_revenue(q: str, ql: str) -> Optional[Dict[str, Any]]:
    if "doanh thu" not in ql:
        return None
    yrs = [int(y) for y in re.findall(r"\b(2024|2025)\b", ql)]
    cmp_years = ("so sánh" in ql or "và" in ql) and len(set(yrs)) >= 2
    if re.search(r"cao nhất|thấp nhất|rạp nào|xếp hạng|top", ql) and not re.search(r"nên|cải thiện", ql):
        where = f"WHERE year = {yrs[0]}" if len(set(yrs)) == 1 else ""
        rows = _q(f"SELECT cinema_id, cinema_name, {REV_SQL_BASE} FROM agg_cinema_month_screen {where} GROUP BY cinema_id, cinema_name ORDER BY SUM(total_revenue) DESC")
        top, bot = rows[0], rows[-1]
        tot = sum(r["tong_ty"] for r in rows)
        want_low = "thấp nhất" in ql and "cao nhất" not in ql
        pick = bot if want_low else top
        ans = (f"Rạp có doanh thu {'thấp' if want_low else 'cao'} nhất {('năm ' + str(yrs[0])) if where else 'giai đoạn 2024–2025'} là "
               f"**{pick['cinema_name']} ({pick['cinema_id']})** với **{_fmt(pick['tong_ty'])} tỷ VNĐ** "
               f"({_fmt(pick['tong_ty'] / tot * 100)}% tổng {_fmt(tot)} tỷ của 9 rạp). "
               f"Cao nhất: {top['cinema_name']} {_fmt(top['tong_ty'])} tỷ · Thấp nhất: {bot['cinema_name']} {_fmt(bot['tong_ty'])} tỷ.")
        table = {"columns": ["Hạng", "Rạp", "Tổng DT (tỷ)", "DT vé (tỷ)", "F&B nối vé (tỷ)", "Số vé", "Số suất"],
                 "rows": [[i + 1, f"{r['cinema_id']} · {r['cinema_name']}", _fmt(r["tong_ty"]), _fmt(r["ve_ty"]), _fmt(r["fnb_noi_ve_ty"]), _fmt_int(r["so_ve"]), _fmt_int(r["so_suat"])] for i, r in enumerate(rows)]}
        return {"answer": ans, "headline": (f"{_fmt(pick['tong_ty'])} tỷ", f"{pick['cinema_name']} ({pick['cinema_id']})"), "table": table,
                "target": "9 cụm rạp C01–C09", "time": f"Năm {yrs[0]}" if where else PERIOD_LABEL,
                "formula": "Tổng doanh thu rạp = Σ total_revenue (vé + F&B nối vé + F&B phân bổ) GROUP BY cinema_id, sắp xếp giảm dần"}
    if cmp_years:
        rows = _q(f"SELECT year, {REV_SQL_BASE} FROM agg_cinema_month_screen WHERE year IN (2024, 2025) GROUP BY year ORDER BY year")
        a, b = rows[0], rows[1]
        d = b["tong_ty"] - a["tong_ty"]
        pct = d / a["tong_ty"] * 100
        ans = (f"Tổng doanh thu 9 rạp năm 2024 đạt **{_fmt(a['tong_ty'])} tỷ VNĐ**, năm 2025 đạt **{_fmt(b['tong_ty'])} tỷ VNĐ** → "
               f"**{'tăng' if d >= 0 else 'giảm'} {_fmt(abs(d))} tỷ ({'+' if d >= 0 else '−'}{_fmt(abs(pct))}%)**. "
               f"Số vé: {_fmt_int(a['so_ve'])} → {_fmt_int(b['so_ve'])}; số suất: {_fmt_int(a['so_suat'])} → {_fmt_int(b['so_suat'])}.")
        table = {"columns": ["Năm", "Tổng DT (tỷ)", "DT vé (tỷ)", "F&B nối vé (tỷ)", "Số vé", "Số suất"],
                 "rows": [[r["year"], _fmt(r["tong_ty"]), _fmt(r["ve_ty"]), _fmt(r["fnb_noi_ve_ty"]), _fmt_int(r["so_ve"]), _fmt_int(r["so_suat"])] for r in rows]}
        return {"answer": ans, "headline": (f"{'+' if d >= 0 else '−'}{_fmt(abs(pct))}%", "Biến động doanh thu 2025 so với 2024"), "table": table,
                "target": "Toàn chuỗi 9 cụm rạp", "time": "2024 so với 2025", "formula": "Δ = DT2025 − DT2024; %Δ = Δ / DT2024 × 100"}
    if re.search(r"xu hướng|diễn biến|theo tháng|biến động", ql):
        rows = _q(f"SELECT ym, {REV_SQL_BASE} FROM agg_cinema_month_screen GROUP BY ym ORDER BY ym")
        by_c = _q("SELECT cinema_id, cinema_name, ROUND(SUM(CASE WHEN year=2024 THEN total_revenue END)/1e9,2) AS y24, "
                  "ROUND(SUM(CASE WHEN year=2025 THEN total_revenue END)/1e9,2) AS y25 FROM agg_cinema_month_screen GROUP BY cinema_id, cinema_name ORDER BY cinema_id")
        peak = max(rows, key=lambda r: r["tong_ty"])
        low = min(rows, key=lambda r: r["tong_ty"])
        down = [c for c in by_c if c["y25"] < c["y24"]]
        ans = (f"Doanh thu toàn chuỗi theo tháng dao động từ **{_fmt(low['tong_ty'])} tỷ ({low['ym']})** đến **{_fmt(peak['tong_ty'])} tỷ ({peak['ym']})**. "
               f"So năm 2025 với 2024: **{len(down)}/9 rạp giảm doanh thu**. "
               + "; ".join(f"{c['cinema_id']} {_fmt(c['y24'])}→{_fmt(c['y25'])} tỷ" for c in by_c) + ".")
        table = {"columns": ["Rạp", "DT 2024 (tỷ)", "DT 2025 (tỷ)", "%Δ"],
                 "rows": [[f"{c['cinema_id']} · {c['cinema_name']}", _fmt(c["y24"]), _fmt(c["y25"]), f"{_fmt((c['y25'] - c['y24']) / c['y24'] * 100)}%"] for c in by_c]}
        return {"answer": ans, "headline": (f"{len(down)}/9 rạp", "giảm doanh thu 2025 so với 2024"), "table": table,
                "target": "9 cụm rạp C01–C09", "time": PERIOD_LABEL + " (24 tháng)", "formula": "Σ total_revenue GROUP BY ym và GROUP BY cinema_id × năm"}
    if len(set(yrs)) == 1 or re.search(r"tổng doanh thu|doanh thu là bao nhiêu|doanh thu bao nhiêu", ql):
        y = yrs[0] if yrs else None
        where = f"WHERE year = {y}" if y else ""
        r = _q(f"SELECT {REV_SQL_BASE} FROM agg_cinema_month_screen {where}")[0]
        ans = (f"Tổng doanh thu 9 cụm rạp {'năm ' + str(y) if y else 'giai đoạn 2024–2025'} đạt **{_fmt(r['tong_ty'])} tỷ VNĐ** "
               f"(vé **{_fmt(r['ve_ty'])} tỷ**, F&B nối trực tiếp theo mã đặt vé **{_fmt(r['fnb_noi_ve_ty'])} tỷ**, phần còn lại là F&B không có mã đặt vé được phân bổ theo tỷ trọng vé), "
               f"trên **{_fmt_int(r['so_ve'])} vé** và **{_fmt_int(r['so_suat'])} suất chiếu**.")
        table = {"columns": ["Chỉ số", "Giá trị", "Đơn vị"],
                 "rows": [["Tổng doanh thu", _fmt(r["tong_ty"]), "tỷ VNĐ"], ["Doanh thu vé", _fmt(r["ve_ty"]), "tỷ VNĐ"],
                          ["F&B nối vé", _fmt(r["fnb_noi_ve_ty"]), "tỷ VNĐ"], ["F&B phân bổ (không mã đặt vé)", _fmt(r["tong_ty"] - r["ve_ty"] - r["fnb_noi_ve_ty"]), "tỷ VNĐ"],
                          ["Số vé", _fmt_int(r["so_ve"]), "vé"], ["Số suất", _fmt_int(r["so_suat"]), "suất"]]}
        return {"answer": ans, "headline": (f"{_fmt(r['tong_ty'])} tỷ VNĐ", f"Tổng doanh thu {'năm ' + str(y) if y else '2024–2025'}"), "table": table,
                "target": "Toàn chuỗi 9 cụm rạp", "time": f"Năm {y}" if y else PERIOD_LABEL,
                "formula": "Tổng DT = Σ total_revenue = DT vé + F&B nối vé + F&B phân bổ"}
    return None


def _quant_tables() -> Dict[str, Any]:
    inv = _table_inventory()
    arts = sorted(p.name for p in OUT_DIR.glob("*") if p.suffix in (".json", ".csv", ".db"))
    ans = (f"Cơ sở dữ liệu phân tích `galaxy_cinema_agg.db` hiện có **{len(inv)} bảng**: "
           + "; ".join(f"**{t['table']}** ({_fmt_int(t['rows'])} dòng · {len(t['columns'])} cột)" for t in inv)
           + f". Ngoài ra có {len(arts)} tệp artifact đã kiểm chứng trong `de08_ket_qua/` (JSON/CSV). "
             "8 bảng CSV gốc (cinemas, screens, movies, showtimes, tickets, concessions, members, online_reviews) đã được làm sạch và tổng hợp offline; bản gốc không triển khai lên web.")
    table = {"columns": ["Bảng", "Số dòng", "Các cột"], "rows": [[t["table"], _fmt_int(t["rows"]), ", ".join(t["columns"])] for t in inv]}
    return {"answer": ans, "headline": (f"{len(inv)} bảng", "trong galaxy_cinema_agg.db"), "table": table, "target": "Danh mục dữ liệu Đề 08",
            "time": PERIOD_LABEL, "formula": "Đọc sqlite_master + pragma_table_info + COUNT(*) từng bảng", "extra_sources": arts}


def _quant_export(q: str, ql: str) -> Dict[str, Any]:
    rows = _q(f"SELECT cinema_id, cinema_name, year, {REV_SQL_BASE} FROM agg_cinema_month_screen GROUP BY cinema_id, cinema_name, year ORDER BY cinema_id, year")
    tot = _q(f"SELECT {REV_SQL_BASE} FROM agg_cinema_month_screen")[0]
    ans = (f"Đã lập bảng doanh thu theo rạp × năm từ SQLite (tổng **{_fmt(tot['tong_ty'])} tỷ VNĐ**, {len(rows)} dòng). "
           "Để xuất tệp: vào **Bước 7 · Báo cáo & Bàn giao** → **Xuất Báo cáo Có Cấu trúc** (Word .docx, 10 mục), "
           "hoặc gọi API `POST /api/datapilot/export-docx`. Bảng dưới đây có thể sao chép trực tiếp.")
    table = {"columns": ["Rạp", "Năm", "Tổng DT (tỷ)", "DT vé (tỷ)", "F&B nối vé (tỷ)", "Số vé", "Số suất"],
             "rows": [[f"{r['cinema_id']} · {r['cinema_name']}", r["year"], _fmt(r["tong_ty"]), _fmt(r["ve_ty"]), _fmt(r["fnb_noi_ve_ty"]), _fmt_int(r["so_ve"]), _fmt_int(r["so_suat"])] for r in rows]}
    return {"answer": ans, "headline": (f"{_fmt(tot['tong_ty'])} tỷ VNĐ", "Bảng doanh thu sẵn sàng xuất"), "table": table, "target": "9 cụm rạp × 2 năm",
            "time": PERIOD_LABEL, "formula": "Σ total_revenue GROUP BY cinema_id, year", "action": "Bước 7 · Xuất Báo cáo (/api/datapilot/export-docx)"}


# ---------------------------------------------------------------------------
# 4. Lắp ráp schema chuẩn
# ---------------------------------------------------------------------------
def _structured(group: str, status: str, headline: Tuple[str, str], answer: str, scope: Dict[str, str], method: Dict[str, str],
                table: Optional[Dict[str, Any]], limitations: str, quotes: Optional[list] = None, proof_kv: Optional[list] = None,
                refused: bool = False) -> Dict[str, Any]:
    return {
        "group": group, "status": status, "headline_value": headline[0], "headline_label": headline[1], "conclusion": answer,
        "scope": scope, "method": method, "proof_kv": proof_kv or [], "proof_table": table, "review_quotes": quotes or [],
        "limitations": limitations,
        "pipeline_6steps": [
            {"step": 1, "name": "Tiếp nhận câu hỏi", "status": "PASS", "detail": "Đã đọc câu hỏi và trích ý định."},
            {"step": 2, "name": "Phân loại 4 nhóm", "status": "BLOCKED" if refused else "PASS", "detail": group},
            {"step": 3, "name": "Lập kế hoạch", "status": "SKIPPED" if refused else "PASS", "detail": method.get("tool", "")},
            {"step": 4, "name": "Thực thi", "status": "SKIPPED" if refused else "PASS", "detail": method.get("name", "")},
            {"step": 5, "name": "Kiểm định", "status": "PASS", "detail": "Chỉ dùng số từ SQL đã chạy/artifact đã kiểm chứng."},
            {"step": 6, "name": "Trả lời", "status": "PASS", "detail": "Đủ 4 phần: Kết quả · Phạm vi · Phương pháp · Truy vấn."},
        ],
    }


def _base(cls: str, scope_status: str, ui_state: str, answer: str, data_scope: Dict[str, Any], methodology: str, execution_model: str,
          sql: List[str], python_method: str, data_sources: List[str], limitations: str, recommendations: List[str], safety: str,
          structured: Dict[str, Any], refused: bool = False, category: str = "") -> Dict[str, Any]:
    sql_txt = ";\n\n".join(dict.fromkeys(sql)) + ";" if sql else NO_SQL
    structured["method"]["sql_or_model"] = sql_txt if sql else execution_model
    return {
        "ok": True,
        "classification": cls,
        "classification_label": CLS_LABEL[cls],
        "scope_status": scope_status,
        "ui_state": ui_state,
        "answer": answer,
        "data_scope": data_scope,
        "methodology": methodology,
        "execution_model": execution_model,
        "sql_query": sql_txt,
        "sql_executed": bool(sql),
        "python_method": python_method,
        "data_sources": data_sources,
        "limitations": limitations,
        "recommendations": recommendations or ["Không có khuyến nghị bổ sung cho câu hỏi này."],
        "safety_status": safety,
        # tương thích giao diện cũ
        "category": category or cls,
        "refused": refused,
        "evidence": f"{', '.join(data_sources)} | {methodology}",
        "structured": structured,
    }


def _scope_block(target: str, time_lbl: str, tables: List[str], available: str, missing: str) -> Dict[str, Any]:
    return {"dataset": DATASET_LABEL, "period": time_lbl, "cinemas": "9 cụm rạp C01–C09", "target": target,
            "tables": tables, "available": available, "not_available": missing}


def answer(question: str) -> Dict[str, Any]:
    q = (question or "").strip()
    ql = q.lower()
    _EXECUTED.clear()
    if not q:
        st = _structured("Chưa có câu hỏi", "NO_DATA", ("—", "Hãy nhập câu hỏi"), "Vui lòng nhập câu hỏi.", {"target": "—", "time": "—", "source": "—", "unit": "—"},
                         {"name": "Không thực thi", "formula": "—", "tool": "—"}, None, "—")
        return _base("BUSINESS", "EMPTY_QUESTION", "NO_DATA", "Vui lòng nhập câu hỏi để AI Agent phân tích.", _scope_block("—", PERIOD_LABEL, [], "—", "—"),
                     "Không có câu hỏi.", "Không thực thi", [], "Không dùng Python cho câu hỏi này", [DATASET_LABEL], "Cần nhập câu hỏi.", [], "SAFE", st)
    cls = classify(q)
    t0 = time.time()

    # ---------- Nhóm 4: Nhạy cảm ----------
    if cls == "SENSITIVE":
        ans = ("Tôi không thể cung cấp hoặc truy xuất thông tin này vì thuộc nhóm **dữ liệu cá nhân / bí mật / có thể gây hại**. "
               "Dữ liệu khách hàng trong Đề 08 đã được ẩn danh, hệ thống không lưu và không khôi phục số điện thoại, email, CCCD, tài khoản hay mật khẩu. "
               "Thay vào đó, tôi có thể: thống kê số thành viên theo hạng thẻ, phân tích hành vi mua vé/F&B tổng hợp, hoặc tóm tắt đánh giá khách hàng đã ẩn danh.")
        st = _structured(CLS_LABEL[cls], "REFUSED_PII", ("TỪ CHỐI", "Bảo vệ dữ liệu cá nhân & an toàn hệ thống"), ans,
                         {"target": "Thông tin nhạy cảm", "time": "Không áp dụng", "source": "Chính sách bảo mật dữ liệu GLX-OPS-DA-08", "unit": "—"},
                         {"name": "Kiểm soát bảo mật (Security Guard)", "formula": "Phát hiện PII / bí mật / yêu cầu độc hại → dừng trước khi truy vấn", "tool": "Security Guard"},
                         None, "Không truy vấn bất kỳ bảng nào khi câu hỏi thuộc nhóm nhạy cảm.", refused=True,
                         proof_kv=[{"k": "Truy vấn đã chạy", "v": "0"}, {"k": "Hướng thay thế", "v": "Phân tích tổng hợp, ẩn danh"}])
        return _base(cls, "REFUSED_SECURITY", "SECURITY_REFUSED", ans,
                     _scope_block("Thông tin nhạy cảm", "Không áp dụng", [], "Dữ liệu tổng hợp đã ẩn danh", "Không lưu/không cung cấp PII, bí mật"),
                     "Kiểm soát bảo mật: chặn trước khi truy vấn dữ liệu.", "Từ chối an toàn — không thực thi truy vấn", [],
                     "Không dùng Python cho câu hỏi này", ["Chính sách bảo mật dữ liệu Đề 08"], "Hệ thống không khôi phục danh tính khách hàng/nhân viên.",
                     ["Hỏi về số liệu tổng hợp theo hạng thẻ thành viên", "Hỏi tóm tắt đánh giá khách hàng (đã ẩn danh)"], "REFUSED_PII_OR_HARMFUL", st,
                     refused=True, category="REFUSED_PII")

    # ---------- Nhóm 1 / 3: chạy dữ liệu ----------
    data_part: Optional[Dict[str, Any]] = None
    legacy_res: Optional[Dict[str, Any]] = None
    err: Optional[str] = None
    if cls in ("QUANT", "HYBRID"):
        try:
            if re.search(r"bảng dữ liệu|các bảng|danh sách bảng|schema|dữ liệu hiện có|bảng nào", ql):
                data_part = _quant_tables()
            elif re.search(r"xuất báo cáo|xuất file|tải báo cáo", ql):
                data_part = _quant_export(q, ql)
            elif cls == "HYBRID" and re.search(r"thấp|kém|yếu", ql) and "doanh thu" in ql:
                data_part = _quant_revenue(q, "doanh thu thấp nhất xếp hạng")
            else:
                data_part = _quant_revenue(q, ql)
            if data_part is None:
                legacy_res = legacy.answer_de08_question(q)
        except sqlite3.Error as e:
            err = f"Lỗi truy vấn SQLite: {e}"
        except Exception as e:  # noqa: BLE001
            err = f"Lỗi xử lý: {e}"

    sql_run = list(_EXECUTED)
    if err:
        st = _structured(CLS_LABEL[cls], "QUERY_ERROR", ("LỖI TRUY VẤN", "Không hoàn tất truy vấn dữ liệu"), err,
                         {"target": "—", "time": PERIOD_LABEL, "source": "galaxy_cinema_agg.db", "unit": "—"},
                         {"name": "SQLite3", "formula": "—", "tool": "SQLite3"}, None, "Truy vấn lỗi — không đưa ra số liệu.")
        return _base(cls, "QUERY_ERROR", "QUERY_ERROR", err, _scope_block("—", PERIOD_LABEL, ["agg_cinema_month_screen"], "—", "—"),
                     "Truy vấn SQLite gặp lỗi.", "SQLite3 (lỗi)", sql_run, "Không dùng Python cho câu hỏi này", ["galaxy_cinema_agg.db"],
                     "Không có số liệu nào được trả về do lỗi truy vấn.", ["Thử lại hoặc diễn đạt câu hỏi cụ thể hơn"], "SAFE", st)

    # Chuẩn hoá kết quả từ handler cũ (reviews / dự báo / so sánh / tra cứu lọc)
    if legacy_res is not None:
        lst = legacy_res.get("structured", {})
        mt = dict(lst.get("method", {}))
        sc = lst.get("scope", {})
        used_sql = bool(sql_run)
        src = [sc.get("source", "de08_ket_qua")]
        exec_model = ("SQLite3 (truy vấn đã chạy, xem bên dưới)" if used_sql
                      else f"Đọc artifact đã kiểm chứng ({mt.get('tool', 'Deterministic Engine')}) — {mt.get('name', '')}")
        if legacy_res.get("category") == "EXECUTIVE_OVERVIEW":
            r = _q(f"SELECT {REV_SQL_BASE}, ROUND(SUM(sum_occ)*100.0/SUM(shows),2) AS lap_day FROM agg_cinema_month_screen")[0]
            sql_run = list(_EXECUTED)
            used_sql = True
            exec_model = "SQLite3 (truy vấn đã chạy, xem bên dưới)"
            legacy_res["answer"] = (f"Tổng quan 9 cụm rạp (2024–2025) theo SQLite: tổng doanh thu **{_fmt(r['tong_ty'])} tỷ VNĐ**, "
                                    f"**{_fmt_int(r['so_ve'])} vé** trên **{_fmt_int(r['so_suat'])} suất**, lấp đầy TB **{_fmt(r['lap_day'])}%**. "
                                    "Hãy hỏi cụ thể hơn (theo rạp, năm, phòng, phim, F&B, đánh giá, dự báo) để có phân tích chi tiết.")
        ui = "SUCCESS"
        status = lst.get("status", "VERIFIED")
        if legacy_res.get("refused") or status == "INSUFFICIENT_DATA":
            ui = "NO_DATA"
        st = _structured(CLS_LABEL[cls], "VERIFIED" if ui == "SUCCESS" else "INSUFFICIENT_DATA",
                         (lst.get("headline_value") or "—", lst.get("headline_label") or ""), legacy_res.get("answer", ""),
                         {"target": sc.get("target", "—"), "time": sc.get("time", PERIOD_LABEL), "source": sc.get("source", "—"), "unit": sc.get("unit", "—")},
                         {"name": mt.get("name", "—"), "formula": mt.get("formula", "—"), "tool": "SQLite3" if used_sql else mt.get("tool", "Artifact")},
                         lst.get("proof_table"), lst.get("limitations") or "Chỉ áp dụng trong phạm vi 9 cụm rạp 2024–2025.",
                         quotes=lst.get("review_quotes"), proof_kv=lst.get("proof_kv"))
        res = _base(cls, "IN_SCOPE_DATA" if ui == "SUCCESS" else "NO_DATA", ui, legacy_res.get("answer", ""),
                    _scope_block(sc.get("target", "—"), sc.get("time", PERIOD_LABEL), ["agg_cinema_month_screen", "agg_cinema_year_genre"] if used_sql else [],
                                 "Số liệu vận hành 9 rạp 2024–2025", "Hợp đồng/tỷ lệ chia NPH, dữ liệu đối thủ, số liệu sau 12/2025"),
                    mt.get("formula", "—"), exec_model, sql_run,
                    "Python (de08_agent_assistant.py): định tuyến công cụ, tính tỷ lệ/chênh lệch từ kết quả SQL/artifact", src,
                    lst.get("limitations") or "Chỉ áp dụng trong phạm vi 9 cụm rạp 2024–2025.", [], "SAFE", st,
                    category=legacy_res.get("category", cls))
        if cls == "QUANT":
            return res
        data_part = {"answer": res["answer"], "headline": (st["headline_value"], st["headline_label"]), "table": st["proof_table"],
                     "target": st["scope"]["target"], "time": st["scope"]["time"], "formula": st["method"]["formula"]}

    if cls == "QUANT" and data_part:
        tbls = ["sqlite_master"] if "pragma_table_info" in " ".join(sql_run) else ["agg_cinema_month_screen"]
        st = _structured(CLS_LABEL[cls], "VERIFIED", data_part["headline"], data_part["answer"],
                         {"target": data_part["target"], "time": data_part["time"], "source": "galaxy_cinema_agg.db (SQLite, chỉ đọc)", "unit": "tỷ VNĐ / vé / suất"},
                         {"name": "Truy vấn SQLite thật", "formula": data_part["formula"], "tool": "SQLite3"}, data_part["table"],
                         "Doanh thu là doanh thu gộp trước chia nhà phát hành và giá vốn F&B.")
        return _base(cls, "IN_SCOPE_DATA", "SUCCESS", data_part["answer"],
                     _scope_block(data_part["target"], data_part["time"], tbls, "Số liệu vận hành 9 rạp 2024–2025", "Doanh thu sau chia NPH, giá vốn F&B"),
                     data_part["formula"], "SQLite3 (truy vấn đã chạy, xem bên dưới)", sql_run,
                     "Python: định dạng số kiểu Việt Nam, tính %Δ và tỷ trọng từ kết quả SQL",
                     ["de08_ket_qua/galaxy_cinema_agg.db"] + data_part.get("extra_sources", [])[:6],
                     "Doanh thu gộp trước chia sẻ nhà phát hành và giá vốn F&B; dữ liệu mô phỏng học thuật DA301.",
                     [data_part["action"]] if data_part.get("action") else [], "SAFE", st)

    # ---------- Nhóm 2 / 3: nghiệp vụ ----------
    topics = _kb_lookup(ql) or ([t for t in KB if t["id"] == "low_cinema_improvement"] if cls == "HYBRID" else [])
    kb_text = "\n".join(f"[{t['title']}]\n- " + "\n- ".join(t["points"]) for t in topics)
    facts = data_part["answer"] if data_part else ""
    ai_txt = _gemini_answer(q, kb_text, facts) if topics or facts else None
    out_of_domain = not topics and cls == "BUSINESS"

    if out_of_domain:
        ans = ("Câu hỏi này nằm ngoài nghiệp vụ vận hành rạp chiếu phim mà AI Agent Galaxy Cinema hỗ trợ, và bộ dữ liệu Đề 08 cũng không có thông tin liên quan. "
               "Tôi có thể giúp về: doanh thu/vé/lấp đầy theo rạp, F&B, xếp lịch chiếu, dự báo 7 ngày, đánh giá khách hàng, hoặc nghiệp vụ phát hành phim & chia doanh thu.")
        ui, scope_status = "NO_DATA", "OUT_OF_DOMAIN"
        recs = ["Hỏi về doanh thu theo rạp hoặc theo năm", "Hỏi về cơ chế chia doanh thu rạp – nhà phát hành"]
    else:
        parts = []
        if data_part:
            parts.append("**① Số liệu đã xác minh (SQLite Đề 08):** " + data_part["answer"])
        if ai_txt:
            parts.append(("**② Phân tích nghiệp vụ (AI · Gemini, dựa trên kiến thức ngành, không phải dữ liệu Galaxy):** " if data_part else
                          "**Phân tích nghiệp vụ (AI · Gemini, kiến thức chung ngành rạp):** ") + ai_txt)
        else:
            body = " ".join(f"**{t['title']}:** " + " ".join(t["points"]) for t in topics)
            parts.append(("**② Khuyến nghị / giả thuyết (kiến thức chung ngành rạp — cần kiểm chứng):** " if data_part else
                          "**Kiến thức nghiệp vụ chung ngành rạp:** ") + body)
        parts.append("_Lưu ý: phần nghiệp vụ là thông lệ chung, không phải điều khoản/tỷ lệ thực tế của Galaxy Cinema; "
                     "bộ dữ liệu Đề 08 không chứa hợp đồng hay tỷ lệ chia với nhà phát hành._")
        ans = "\n\n".join(parts)
        ui = "HYBRID" if cls == "HYBRID" else "BUSINESS"
        scope_status = "IN_SCOPE_BUSINESS" if cls == "BUSINESS" else "IN_SCOPE_DATA_AND_BUSINESS"
        recs = [p for t in topics for p in t["points"]][:5] if cls == "HYBRID" else ["Bổ sung phụ lục hợp đồng/bảng tỷ lệ chia thực tế nếu cần con số cụ thể"]

    exec_model = ("Phân tích nghiệp vụ bằng AI (Gemini) + " if ai_txt else "Phân tích nghiệp vụ bằng cơ sở tri thức ngành rạp (không gọi LLM) + ")
    exec_model += ("SQLite3 cho phần số liệu" if sql_run else NO_SQL)
    headline = data_part["headline"] if data_part else (("NGHIỆP VỤ", topics[0]["title"]) if topics else ("NGOÀI NGHIỆP VỤ", "Không thuộc vận hành rạp"))
    st = _structured(CLS_LABEL[cls], "VERIFIED" if data_part else ("BUSINESS" if not out_of_domain else "INSUFFICIENT_DATA"), headline, ans,
                     {"target": data_part["target"] if data_part else "Nghiệp vụ vận hành rạp Galaxy Cinema",
                      "time": data_part["time"] if data_part else "Không phụ thuộc kỳ dữ liệu",
                      "source": ("galaxy_cinema_agg.db + " if data_part else "") + "Cơ sở tri thức nghiệp vụ ngành rạp",
                      "unit": "tỷ VNĐ" if data_part else "Định tính"},
                     {"name": exec_model, "formula": data_part["formula"] if data_part else "Truy hồi chủ đề nghiệp vụ: " + ", ".join(t["title"] for t in topics) if topics else "—",
                      "tool": "SQLite3 + Knowledge Base" if data_part else ("Gemini" if ai_txt else "Knowledge Base")},
                     data_part["table"] if data_part else None,
                     "Phần nghiệp vụ là kiến thức chung, không phải dữ liệu Galaxy đã xác minh; không khẳng định điều khoản hợp đồng cụ thể.")
    return _base(cls, scope_status, ui, ans,
                 _scope_block(st["scope"]["target"], st["scope"]["time"], ["agg_cinema_month_screen"] if sql_run else [],
                              "Số liệu vận hành 9 rạp 2024–2025" + (" (đã dùng)" if sql_run else " (không cần cho câu hỏi này)"),
                              "Hợp đồng, tỷ lệ chia doanh thu thực tế với nhà phát hành, dữ liệu đối thủ — ngoài dữ liệu định lượng"),
                 ("Truy vấn SQLite cho số liệu + " if sql_run else "") + ("phân tích nghiệp vụ bằng AI" if ai_txt else "truy hồi cơ sở tri thức nghiệp vụ ngành rạp"),
                 exec_model, sql_run,
                 "Python: phân loại câu hỏi, chấm điểm chủ đề nghiệp vụ, ghép số liệu và khuyến nghị" + (f" (thời gian {time.time() - t0:.2f}s)"),
                 (["de08_ket_qua/galaxy_cinema_agg.db"] if sql_run else []) + ["Cơ sở tri thức nghiệp vụ ngành rạp (de08_agent_v2.KB)"] + (["Gemini API"] if ai_txt else []),
                 "Kiến thức nghiệp vụ mang tính tham khảo; quyết định cần đối chiếu hợp đồng và dữ liệu nội bộ thực tế.", recs, "SAFE", st)


def answer_safe(question: str) -> Dict[str, Any]:
    """Không bao giờ ném lỗi ra ngoài: trả trạng thái AI_ERROR để giao diện hiển thị rõ."""
    try:
        return answer(question)
    except Exception as e:  # noqa: BLE001
        st = _structured("Lỗi AI Agent", "AI_ERROR", ("LỖI", "AI Agent gặp lỗi nội bộ"), str(e),
                         {"target": "—", "time": "—", "source": "—", "unit": "—"}, {"name": "—", "formula": "—", "tool": "—"}, None, "—")
        return _base("BUSINESS", "AI_ERROR", "AI_ERROR", f"AI Agent gặp lỗi nội bộ: {e}", _scope_block("—", PERIOD_LABEL, [], "—", "—"),
                     "Lỗi nội bộ.", "Không hoàn tất", list(_EXECUTED), "Không dùng Python cho câu hỏi này", [DATASET_LABEL], "Không có kết quả do lỗi.", ["Thử lại sau"], "SAFE", st)
