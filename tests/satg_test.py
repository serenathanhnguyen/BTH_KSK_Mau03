# -*- coding: utf-8 -*-
"""Kiem tra rieng cot Sieu am tuyen giap (SATG, them 13/12/2026).
Chay: python3 tests/satg_test.py
Dung ban sao sample_data/mau_03_sample_fake.xlsx (du lieu hu cau) co them cot SATG."""
import sys, os, json, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl
from openpyxl.utils import get_column_letter, column_index_from_string
import reader
import mapping as mapping_mod
import pipeline
import report as report_mod

MANUAL_MAP = {"alt": "kskdk_shm_alat_gpt", "ast": "kskdk_shm_asat_got",
              "ure": "kskdk_shm_ure", "creatinin": "kskdk_shm_creatinin",
              "glucose": "kskdk_shm_duongmau",
              "acid_uric": None, "cholesterol": None, "triglycerid": None,
              "hdl": None, "ldl": None, "satq": None, "satg": None}
META = dict(don_vi_chu_quan="UBND PHUONG X", tram_y_te="TRẠM Y TẾ",
            doi_tuong="CB-NV TEST", nam="2026", nguoi_lap_bang="Test", giam_doc="")


def main():
    cfg = mapping_mod.load_mapping("mapping.json")
    lab_ref = json.load(open("lab_reference.json", encoding="utf-8"))
    cbc_ref = json.load(open("cbc_reference.json", encoding="utf-8"))
    tmpdir = tempfile.mkdtemp()
    try:
        # 1) file chua co cot SATG -> cot bi an, khong anh huong gi
        rr0 = reader.read_m03("sample_data/mau_03_sample_fake.xlsx")
        rec0 = pipeline.process_all(rr0, MANUAL_MAP, lab_ref, cbc_ref, hb_source_unit="g/dL")
        assert all(r["satg"] is None for r in rec0)
        ids0 = [c["id"] for c in mapping_mod.ordered_enabled_columns(cfg, pipeline.column_availability(rec0))]
        assert "satg" not in ids0
        print("OK SATG: khong co du lieu -> cot bi an")

        # 2) them cot SATG vao ban sao: nguoi 1 = cau binh thuong, nguoi 2 = bat thuong, nguoi 3 = trong
        path = os.path.join(tmpdir, "sample_satg.xlsx")
        wb = openpyxl.load_workbook("sample_data/mau_03_sample_fake.xlsx")
        ws = wb["ThongTinHanhChinh"]
        col = ws.max_column + 1
        ws.cell(row=4, column=col).value = "SATG"
        ws.cell(row=5, column=col).value = "HIỆN CHƯA THẤY BẤT THƯỜNG TRÊN SIÊU ÂM TUYẾN GIÁP"
        ws.cell(row=6, column=col).value = "NHÂN GIÁP THÙY PHẢI 5MM, TIRADS 3"
        # X-quang: nguoi 3 bat thuong (cac nguoi con lai la 'Phổi sáng bình thường')
        xq_col = [c for c in range(1, ws.max_column + 1) if ws.cell(row=4, column=c).value == "kskdk_chuan_doan_hinh_anh"][0]
        ws.cell(row=7, column=xq_col).value = "TĂNG ĐẬM RỐN PHỔI"
        wb.save(path)

        rr = reader.read_m03(path)
        assert "SATG" in rr.kw_to_cols
        mm = dict(MANUAL_MAP, satg="SATG")
        recs = pipeline.process_all(rr, mm, lab_ref, cbc_ref, hb_source_unit="g/dL", sort_by_ten=True)
        by = {r["cccd"]: r for r in recs}
        a, b, c = by["000000000001"], by["000000000002"], by["000000000003"]
        assert a["satg"] == "bt", a["satg"]
        assert b["satg"] == "x", b["satg"]
        assert c["satg"] is None
        # X-quang: 'Phổi sáng bình thường' -> bt; khac -> x
        assert a["xq"] == "bt" and c["xq"] == "x", (a["xq"], c["xq"])
        assert "SATG" not in (a["danhgia"] or ""), a["danhgia"]
        assert "SATG Nhân giáp thùy phải 5mm" in (b["danhgia"] or ""), b["danhgia"]
        print("OK SATG: bt/x dung; binh thuong khong vao Danh gia; bat thuong vao Danh gia:", b["danhgia"])

        # GHI CHU: ket qua 'x' duoc them NGUYEN VAN o cuoi, cach nhau bang dau phay
        assert a["ghichu"] == "Bình thường, hẹn khám định kỳ lần sau", a["ghichu"]
        assert b["ghichu"].endswith(", NHÂN GIÁP THÙY PHẢI 5MM, TIRADS 3"), b["ghichu"]
        assert c["ghichu"] == "Có yếu tố nguy cơ, cần theo dõi thêm, TĂNG ĐẬM RỐN PHỔI", c["ghichu"]
        print("OK Ghi chu them nguyen van ket qua x (X-quang / Sieu am):", c["ghichu"])

        # cac cau 'HIEN CHUA THAY BAT THUONG...' cua sieu am tong quat / vu cung la binh thuong
        import transforms as T
        for s in ("HIỆN CHƯA THẤY BẤT THƯỜNG TRÊN SIÊU ÂM TỔNG QUÁT",
                  "HIỆN CHƯA THẤY BẤT THƯỜNG TRÊN SIÊU ÂM TUYẾN GIÁP",
                  "HIỆN CHƯA THẤY BẤT THƯỜNG TRÊN SIÊU ÂM TUYẾN VÚ"):
            assert T.sieuam_flag(s)[0] == "bt", s
        assert T.sieuam_flag("Hiện chưa thấy bất thường  ở gan")[0] == "bt"
        assert T.sieuam_flag("NHÂN GIÁP THÙY PHẢI 5MM")[0] == "x"
        assert T.sieuam_flag("") == (None, None)
        print("OK Sieu am: co chu 'CHUA THAY BAT THUONG' -> bt, khac -> x")

        # 3) xuat Excel: cot nam sau SATQ (neu co), truoc Xep loai, dung du lieu + cong thuc TONG CONG
        avail = pipeline.column_availability(recs)
        assert avail["satg"] is True
        enabled = mapping_mod.ordered_enabled_columns(cfg, avail)
        ids = [x["id"] for x in enabled]
        assert "satg" in ids and ids.index("satg") < ids.index("xeploai")
        out = os.path.join(tmpdir, "out_satg.xlsx")
        report_mod.build_report(recs, enabled, META, out)
        wo = openpyxl.load_workbook(out).active
        sa = [i for i in range(1, wo.max_column + 1) if wo.cell(row=8, column=i).value == "Siêu âm tuyến giáp"]
        assert len(sa) == 1, "Khong tim thay cot 'Siêu âm tuyến giáp' trong file xuat"
        sa = sa[0]
        letter = get_column_letter(sa)
        xl = [i for i in range(1, wo.max_column + 1) if wo.cell(row=7, column=i).value == "Xếp loại"][0]
        assert sa < xl
        row_of = {r["cccd"]: 9 + i for i, r in enumerate(recs)}
        assert wo.cell(row=row_of["000000000001"], column=sa).value == "bt"
        assert wo.cell(row=row_of["000000000002"], column=sa).value == "x"
        n = len(recs)
        assert wo.cell(row=9 + n, column=sa).value == f"=COUNTA({letter}9:{letter}{8 + n})"
        print("OK SATG xuat ra Excel: cot", letter, "(truoc Xep loai) dung du lieu + cong thuc TONG CONG")

        # 4) neu SATQ cung co: SATG phai nam ngay sau SATQ
        wb2 = openpyxl.load_workbook(path)
        w2 = wb2["ThongTinHanhChinh"]
        col2 = w2.max_column + 1
        w2.cell(row=4, column=col2).value = "SATQ"
        w2.cell(row=5, column=col2).value = "SIÊU ÂM BỤNG: GAN NHIỄM MỠ ĐỘ 1"
        w2.cell(row=6, column=col2).value = "Hiện chưa thấy bất thường trên siêu âm tổng quát"
        path2 = os.path.join(tmpdir, "sample_satq_satg.xlsx")
        wb2.save(path2)
        rr2 = reader.read_m03(path2)
        recs2 = pipeline.process_all(rr2, dict(mm, satq="SATQ"), lab_ref, cbc_ref, hb_source_unit="g/dL", sort_by_ten=True)
        enabled2 = mapping_mod.ordered_enabled_columns(cfg, pipeline.column_availability(recs2))
        ids2 = [x["id"] for x in enabled2]
        assert ids2.index("satg") == ids2.index("satq") + 1, ids2
        by2 = {r["cccd"]: r for r in recs2}
        assert by2["000000000001"]["satq"] == "x" and by2["000000000002"]["satq"] == "bt"
        assert by2["000000000001"]["ghichu"] == "Bình thường, hẹn khám định kỳ lần sau, SIÊU ÂM BỤNG: GAN NHIỄM MỠ ĐỘ 1", by2["000000000001"]["ghichu"]
        out2 = os.path.join(tmpdir, "out_both.xlsx")
        report_mod.build_report(recs2, enabled2, META, out2)
        wo2 = openpyxl.load_workbook(out2).active
        heads = {wo2.cell(row=8, column=i).value: i for i in range(1, wo2.max_column + 1) if wo2.cell(row=8, column=i).value}
        assert heads["Siêu âm tuyến giáp"] == heads["Siêu âm tổng quát"] + 1
        print("OK SATG nam ngay sau Siêu âm tổng quát trong bảng tổng hợp")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    print("\nTAT CA KIEM TRA SATG DEU PASS.")


if __name__ == "__main__":
    main()
