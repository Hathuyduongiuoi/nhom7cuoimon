#!/usr/bin/env python3
"""Sinh bộ dữ liệu dự phòng tĩnh (du_lieu_du_phong/) cho web DataPilot AI — Đề 08 Galaxy Cinema.

Khi API Python trên Vercel lỗi (500/404/timeout), index.html tự nạp các tệp JSON này
để màn hình vẫn có số liệu thật đã kiểm chứng, kèm thông báo rõ mã lỗi.

Cách chạy (từ thư mục AGENT QTKD2):
    python3 server_agent_nhom7.py --host 127.0.0.1 --port 8090   # cửa sổ 1
    python3 tao_du_lieu_du_phong.py                               # cửa sổ 2

Chỉ đọc API, không sửa dữ liệu gốc. Chạy lại mỗi khi số liệu backend thay đổi.
"""
from __future__ import annotations

import json
import shutil
import sys
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8090"
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "du_lieu_du_phong"

GET_ENDPOINTS = {
    "/api/health": "health.json",
    "/api/de08/summary": "de08_summary.json",
    "/api/datapilot/l3/proactive": "l3_proactive.json",
    "/api/datapilot/full-bundle": "full_bundle.json",
    "/api/datapilot/ops-dashboard": "ops_dashboard.json",
    "/api/datapilot/overview": "overview.json",
    "/api/datapilot/evidence": "evidence.json",
    "/api/datapilot/plan": "plan.json",
    "/api/datapilot/discovery": "discovery.json",
    "/api/datapilot/l3/benchmark": "l3_benchmark.json",
    "/api/bi/kpis": "bi_kpis.json",
    "/api/bi/monitoring": "bi_monitoring.json",
    "/api/cms/articles": "cms_articles.json",
}

PERIODS = ["ALL", "2025", "2024", "Q4_2025", "C07_CRISIS"]
OPS_PERIODS = ["ALL", "2025", "2024", "Q4_2025", "CRISIS_2025", "C07_CRISIS"]
CINEMAS = ["ALL"] + [f"C0{i}" for i in range(1, 10)]
SCREENS = ["ALL", "2D", "Màn hình lớn", "3D"]


def safe(s: str) -> str:
    return s.replace(" ", "_").replace("à", "a").replace("ì", "i").replace("ớ", "o")


def call(path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def dump(name: str, obj: dict) -> None:
    p = OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for path, name in GET_ENDPOINTS.items():
        dump(name, call(path))
        print("OK", path)
    for rs in (True, False):
        dump(f"l3_milp_rs{int(rs)}.json", call("/api/datapilot/l3/milp", {"est_fb_per_ticket_vnd": 19100, "allow_partner_rightsize": rs}))
    print("OK milp")
    dump("qa_evaluate_9layers.json", call("/api/qa/evaluate-9layers", {"project_id": "DEMO-DE08"}))
    print("OK 9 lớp")
    n = 0
    for pe in PERIODS:
        for ci in CINEMAS:
            for sc in SCREENS:
                rep = call("/api/datapilot/report-live", {"period": pe, "cinema_id": ci, "screen_type": sc})
                dump(f"report_live/{safe(pe)}__{ci}__{safe(sc)}.json", rep)
                n += 1
    print("OK report-live", n, "tổ hợp lọc")
    n = 0
    for pe in OPS_PERIODS:
        for ci in CINEMAS:
            for sc in SCREENS:
                d = call("/api/datapilot/ops-dashboard", {"period": pe, "cinema_id": ci, "screen_type": sc})
                dump(f"ops_dashboard/{safe(pe)}__{ci}__{safe(sc)}.json", d)
                n += 1
    print("OK ops-dashboard", n, "tổ hợp lọc")
    shutil.copy2(ROOT / "de08_ket_qua" / "bg3_showtime_fact_sample.csv", OUT / "bg3_showtime_fact_sample.csv")
    print("Xong →", OUT)


if __name__ == "__main__":
    main()
