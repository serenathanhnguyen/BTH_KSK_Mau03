# -*- coding: utf-8 -*-
"""
app.py — Giao dien Streamlit cho ung dung xuat Bang Tong Hop KSK.

Chay thu: streamlit run app.py

LUU Y BAO MAT (muc 5 khung nguyen tac):
  File du lieu kham thuc te CHI di qua phien lam viec Streamlit nay trong bo
  nho, KHONG duoc luu vao repo/GitHub. Khong ghi log ten/CCCD ra ngoai
  (console, file log) o bat ky dau trong ung dung.
"""
import io
import json
from collections import Counter

import streamlit as st

import reader
import mapping as mapping_mod
import pipeline
import report as report_mod
import transforms as T

st.set_page_config(page_title="Bảng Tổng Hợp KSK", layout="wide")

LAB_ID_TO_KEY = {"alt": "alt", "ast": "ast", "ure": "ure", "cre": "creatinin",
                  "aciduric": "acid_uric", "glu": "glucose", "cho": "cholesterol",
                  "tri": "triglycerid", "hdl": "hdl", "ldl": "ldl"}
NO_KEYWORD_LAB_IDS = ["aciduric", "cho", "tri", "hdl", "ldl"]  # chua co keyword mac dinh trong mapping.json

# Cac chi so/muc KHONG co keyword co dinh trong Mau 03 chinh thuc - cho anh xa
# thu cong qua dropdown o Muc 3. Moi dong: (key dung trong manual_map/pipeline,
# nhan hien thi, danh sach keyword UU TIEN de TU DONG chon san trong dropdown -
# xet theo thu tu, chon keyword DAU TIEN co mat trong file dang xu ly).
# Neu Jo tu them cot vao file Mau 03 voi DUNG cac ten keyword nay (CHO, TRI,
# HDL, LDL, URIC, SATQ, SATG, SAV, XQ) thi dropdown tuong ung se TU DONG chon san cot
# do ngay khi tai file len - khong can bam chon lai moi lan (yeu cau Jo 30/09/2026).
# "XQ"/"xq" va "sieu_am_2_tuyen_vu" duoc giu la uu tien thu 2 de KHONG lam hong
# file Mau 03 chuan (da co san 2 cot nay voi keyword goc, hoat dong tu truoc gio).
EXTRA_MANUAL_FIELDS = [
    ("acid_uric", "Acid Uric", ["URIC"]),
    ("cholesterol", "Cholesterol toàn phần (CHO)", ["CHO"]),
    ("triglycerid", "Triglycerid (TRI)", ["TRI"]),
    ("hdl", "HDL-Cholesterol", ["HDL"]),
    ("ldl", "LDL-Cholesterol", ["LDL"]),
    ("satq", "Siêu âm tổng quát (SATQ)", ["SATQ", "sieu_am_tong_quat"]),
    ("satg", "Siêu âm tuyến giáp (SATG)", ["SATG"]),
    ("satv", "Siêu âm vú (SAV)", ["SAV", "sieu_am_2_tuyen_vu"]),
    ("xq", "X-quang (XQ)", ["XQ", "kskdk_chuan_doan_hinh_anh"]),
]


@st.cache_data(show_spinner=False)
def _load_configs():
    cfg = mapping_mod.load_mapping("mapping.json")
    with open("lab_reference.json", "r", encoding="utf-8") as f:
        lab_ref = json.load(f)
    with open("cbc_reference.json", "r", encoding="utf-8") as f:
        cbc_ref = json.load(f)
    return cfg, lab_ref, cbc_ref


def main():
    st.title("Bảng Tổng Hợp Phân Loại Sức Khỏe — từ file Mẫu 03")
    cfg, lab_ref, cbc_ref = _load_configs()

    if lab_ref["meta"]["trang_thai"] != "":
        for key, ref in lab_ref["mau"].items():
            if ref.get("can_xac_nhan"):
                st.warning(
                    f"Ngưỡng tham chiếu cho **{key}** chưa được xác nhận lại "
                    f"({ref.get('ghi_chu', '')}). Đang dùng tạm {ref['duoi']}–{ref['tren']} {ref['don_vi']}."
                )

    uploaded = st.file_uploader("Tải lên file Mẫu 03 (.xlsx)", type=["xlsx"])
    if not uploaded:
        st.info("Tải lên file Mẫu 03 (sheet ThongTinHanhChinh) để bắt đầu.")
        return

    try:
        rr = reader.read_m03(io.BytesIO(uploaded.getvalue()))
    except Exception as e:
        st.error(f"Không đọc được file: {e}")
        return

    with st.expander("Kiểm tra đầu vào (bấm để xem chi tiết)", expanded=True):
        c1, c2, c3 = st.columns(3)
        c1.metric("Số dòng đã quét", rr.total_rows_scanned)
        c2.metric("Số người hợp lệ", rr.total_valid_rows)
        c3.metric("Dòng bỏ qua", len(rr.skipped_rows))
        if rr.skipped_rows:
            st.write("Lý do bỏ qua:", rr.skipped_rows)
        if rr.duplicate_keywords:
            st.warning(f"Keyword trùng vị trí trong file: {rr.duplicate_keywords} "
                       f"(ứng dụng đang lấy giá trị ở vị trí đầu tiên tìm thấy).")
        found = sorted(rr.kw_to_cols.keys())
        st.caption(f"Đã nhận diện {len(found)} keyword ở hàng {rr.keyword_row}.")

        # CCCD trung
        cccds = [row.get("dinh_danh_ca_nhan") for row in rr.rows]
        dup = [k for k, v in Counter([c for c in cccds if c]).items() if v > 1]
        if dup:
            st.warning(f"Có {len(dup)} CCCD xuất hiện nhiều lần — kiểm tra lại trước khi gộp: {dup}")

    st.subheader("1. Thông tin tiêu đề báo cáo")
    colA, colB = st.columns(2)
    with colA:
        don_vi_chu_quan = st.text_input("Đơn vị chủ quản", "ỦY BAN NHÂN DÂN PHƯỜNG NHIÊU LỘC")
        tram_y_te = st.text_input("Tên trạm/cơ sở", "TRẠM Y TẾ")
        doi_tuong = st.text_input("Đối tượng khám (điền sau 'PHÂN LOẠI SỨC KHỎE')", "CB-NV ...")
    with colB:
        nam = st.text_input("Năm khám", "2026")
        nguoi_lap_bang = st.text_input("Người lập bảng", "Nguyễn Thị Ngọc Sương")
        giam_doc = st.text_input("Tên Giám đốc (để trống nếu chưa cần)", "")

    st.subheader("2. Cấu hình xử lý")
    c1, c2, c3 = st.columns(3)
    with c1:
        hb_unit = st.selectbox(
            "Đơn vị Hb thực tế trong file này",
            ["Tự động nhận dạng", "g/dL", "g/L"], index=0,
            help="Tự động: số từ 30 trở lên (vd 110, 130) hiểu là g/L; số dưới 30 (vd 11.0, 13.0) "
                 "hiểu là g/dL — nhận dạng riêng từng giá trị rồi quy đổi để đánh giá. "
                 "Chỉ chọn g/dL hoặc g/L thủ công nếu muốn ép một đơn vị cho cả file.",
        )
        if hb_unit == "Tự động nhận dạng":
            hb_unit = "auto"
    with c2:
        urine_enabled = st.checkbox("Tự đánh giá bt/x cho nước tiểu (tỉ trọng/pH + các chỉ số định tính)", value=True)
        urine_kieu_label = st.selectbox(
            "Kiểu report nước tiểu (đơn vị)",
            list(T.URINE_KIEU_LABELS.values()), index=0,
            help="Kiểu 1: Negative/Normal, đơn vị quy ước (Cell/uL, mg/dL) như phiếu Medinet. "
                 "Kiểu 2: đơn vị SI (Leu/uL, Ery/uL, g/L, mmol/L, µmol/L) như bảng thống kê LIS. "
                 "Ngưỡng từng kiểu chỉnh trong lab_reference.json → nuoc_tieu → dinh_tinh. "
                 "Có chỉ số ngoài tham chiếu → ô Nước tiểu ghi 'x' (in đậm, tô đỏ).",
        )
        urine_kieu = {v: k for k, v in T.URINE_KIEU_LABELS.items()}[urine_kieu_label]
    with c3:
        icd_fallback = st.checkbox("Cho phép ghép ICD khi Ghi rõ & Kết luận đều trống", value=True)
    sort_by_ten = st.checkbox("Sắp xếp theo cột TÊN (A→Z, theo bảng chữ cái tiếng Việt)", value=True)

    st.subheader("2b. Khoảng tham chiếu bình thường của các chỉ số xét nghiệm")
    st.caption("Mặc định là các giá trị hiện đang dùng (lấy từ lab_reference.json / cbc_reference.json). "
               "Nếu phòng xét nghiệm đổi khoảng bình thường thì sửa trực tiếp ở đây — áp dụng cho lần xử lý này; "
               "không sửa thì giữ nguyên mặc định. Giá trị cao hơn 'Cao nhất' → in đậm đỏ; thấp hơn 'Thấp nhất' → in nghiêng.")
    import copy
    lab_ref = copy.deepcopy(lab_ref)
    cbc_ref = copy.deepcopy(cbc_ref)
    with st.expander("Xem / chỉnh khoảng tham chiếu", expanded=False):
        def _range_inputs(container, label, rng, key, unit=""):
            """2 o nhap Thap nhat / Cao nhat, mac dinh = gia tri hien tai trong rng (dict duoi/tren)."""
            a, b = container.columns(2)
            lo = a.number_input(f"{label} — thấp nhất {unit}", value=float(rng["duoi"]), format="%.3f", key=f"{key}_lo")
            hi = b.number_input(f"{label} — cao nhất {unit}", value=float(rng["tren"]), format="%.3f", key=f"{key}_hi")
            rng["duoi"], rng["tren"] = lo, hi

        st.markdown("**Sinh hóa máu**")
        LAB_LABELS = {"alt": "ALT (GPT)", "ast": "AST (GOT)", "ure": "Urê", "creatinin": "Creatinin",
                      "acid_uric": "Acid Uric", "glucose": "Glucose", "cholesterol": "Cholesterol toàn phần",
                      "triglycerid": "Triglycerid", "hdl": "HDL-Cholesterol", "ldl": "LDL-Cholesterol"}
        for k, lbl in LAB_LABELS.items():
            if k in lab_ref["mau"]:
                _range_inputs(st, lbl, lab_ref["mau"][k], f"ref_lab_{k}", f"({lab_ref['mau'][k].get('don_vi', '')})")
        st.markdown("**Nước tiểu**")
        _range_inputs(st, "Tỉ trọng", lab_ref["nuoc_tieu"]["titrong"], "ref_nt_titrong")
        _range_inputs(st, "pH", lab_ref["nuoc_tieu"]["ph"], "ref_nt_ph")
        st.markdown("**Công thức máu**")
        hb_rng = cbc_ref["nguong"]["hb"]["nhom"]["nam"]
        _range_inputs(st, "Hb", hb_rng, "ref_cbc_hb", "(g/dL)")
        if hb_rng is not None and cbc_ref["nguong"]["hb"]["nhom"].get("nu_khong_thai") is not None:
            cbc_ref["nguong"]["hb"]["nhom"]["nu_khong_thai"] = dict(hb_rng)  # dung chung nam / nu khong thai nhu truoc
        for k, lbl in (("mcv", "MCV"), ("wbc", "Bạch cầu (WBC)"), ("plt", "Tiểu cầu (PLT)"), ("rbc", "Hồng cầu (RBC)")):
            if k in cbc_ref["nguong"]:
                _range_inputs(st, lbl, cbc_ref["nguong"][k]["nhom"]["mac_dinh"], f"ref_cbc_{k}",
                              f"({cbc_ref['nguong'][k].get('don_vi', '')})")

    st.subheader("3. Ánh xạ thủ công cho các chỉ số chưa có keyword mặc định")
    st.caption("Cholesterol/Triglycerid/HDL/LDL/Acid Uric/Siêu âm tổng quát/Siêu âm tuyến giáp/Siêu âm vú/X-quang thường KHÔNG có "
               "keyword cố định trong Mẫu 03 — chọn đúng cột nguồn nếu file này có đo các chỉ số này, để trống "
               "nếu không có. Mẹo: nếu bạn tự thêm cột vào file Mẫu 03 với đúng tên CHO, TRI, HDL, LDL, URIC, "
               "SATQ, SATG, SAV, XQ thì ô tương ứng bên dưới sẽ TỰ ĐỘNG chọn sẵn cột đó, không cần bấm chọn lại mỗi lần.")
    available_keywords = [""] + sorted(rr.kw_to_cols.keys())
    _lower_to_kw = {k.lower(): k for k in rr.kw_to_cols}  # nhan dang khong phan biet hoa/thuong (uric, cho, SATG...)
    manual_map = {}
    cols_ui = st.columns(3)
    default_kw = {"alt": "kskdk_shm_alat_gpt", "ast": "kskdk_shm_asat_got",
                  "ure": "kskdk_shm_ure", "creatinin": "kskdk_shm_creatinin",
                  "glucose": "kskdk_shm_duongmau"}
    for key, kw in default_kw.items():
        manual_map[key] = kw if kw in rr.kw_to_cols else None

    def _auto_index(candidates):
        """Tra ve vi tri trong available_keywords cua keyword UU TIEN DAU TIEN
        (theo thu tu candidates) thuc su co mat trong file dang xu ly, de dropdown
        tu chon san - hoac 0 (de trong) neu khong co keyword nao khop."""
        for kw in candidates:
            real = _lower_to_kw.get(kw.lower())
            if real is not None:
                return available_keywords.index(real)
        return 0

    for i, (key, label, candidates) in enumerate(EXTRA_MANUAL_FIELDS):
        with cols_ui[i % 3]:
            choice = st.selectbox(
                f"Cột cho '{label}'", available_keywords,
                index=_auto_index(candidates), key=f"map_{key}",
            )
            manual_map[key] = choice or None

    cfg_local = dict(cfg)

    if st.button("Xử lý dữ liệu", type="primary"):
        records = pipeline.process_all(
            rr, manual_map, lab_ref, cbc_ref,
            hb_source_unit=hb_unit, urine_enabled=urine_enabled,
            icd_fallback_enabled=icd_fallback, sort_by_ten=sort_by_ten,
            urine_kieu=urine_kieu,
        )
        st.session_state["records"] = records
        st.session_state["meta"] = dict(
            don_vi_chu_quan=don_vi_chu_quan, tram_y_te=tram_y_te, doi_tuong=doi_tuong,
            nam=nam, nguoi_lap_bang=nguoi_lap_bang, giam_doc=giam_doc,
        )

    if "records" not in st.session_state:
        return

    records = st.session_state["records"]
    meta = st.session_state["meta"]

    # Chi dung avail TINH THAT tu du lieu da xu ly (pipeline.column_availability) -
    # KHONG con "availability_preview" tu viec da chon keyword hay chua, vi no ep
    # cot hien ra ke ca khi cot do KHONG co du lieu thuc (loi Jo bao 30/09/2026,
    # ro nhat o Sieu am vu: co chon keyword mac dinh nhung file khong do chi so nay).
    avail = pipeline.column_availability(records)
    enabled_cols = mapping_mod.ordered_enabled_columns(cfg, availability=avail)

    st.subheader("4. Chọn cột hiển thị trong báo cáo")
    mode = st.radio("Chế độ cột", ["Giống mẫu BTH (tự động ẩn cột trống)", "Tự chọn cột"], index=0)
    if mode == "Tự chọn cột":
        all_ids = [c["id"] for c in cfg["columns"]]
        labels = {c["id"]: c["label"].replace("\n", " ") for c in cfg["columns"]}
        default_selected = [c["id"] for c in enabled_cols]
        chosen = st.multiselect("Các cột sẽ xuất ra báo cáo", all_ids,
                                default=default_selected, format_func=lambda i: labels[i])
        enabled_cols = [mapping_mod.get_column(cfg, i) for i in chosen]
        enabled_cols = sorted(enabled_cols, key=lambda c: c["order"])

    st.subheader("5. Thống kê xếp loại")
    dist = Counter(r.get("xeploai") for r in records)
    st.write({f"Loại {k}" if k else "Chưa xếp loại": v for k, v in sorted(dist.items(), key=lambda x: (x[0] is None, x[0]))})

    st.subheader("6. Xem trước & chỉnh sửa thủ công (Đánh giá / Ghi chú / CTM / Cảnh báo)")
    st.caption("Sửa trực tiếp trong bảng bên dưới nếu cần — nội dung đã sửa sẽ được dùng khi xuất Excel. "
               "Không tự động ghi chẩn đoán bệnh vào CTM. Cột Đánh giá tự tạo từ mã ICD từng chuyên khoa "
               "(tên bệnh ngắn gọn, bỏ 'mất răng' ở Răng hàm mặt) — kiểm tra/sửa lại nếu cần.")
    import pandas as pd
    preview_rows = []
    for r in records:
        preview_rows.append({
            "STT": r["stt"], "Họ tên": r["hoten"], "CCCD": r["cccd"],
            "Xếp loại": r["xeploai"], "CTM": r["ctm"], "Đánh giá": r["danhgia"],
            "Ghi chú": r["ghichu"], "Cảnh báo": r["canhbao"],
        })
    df = pd.DataFrame(preview_rows)
    edited = st.data_editor(df, use_container_width=True, num_rows="fixed", key="editor")

    # ap dung chinh sua thu cong nguoc lai vao records (theo STT)
    edited_by_stt = {row["STT"]: row for row in edited.to_dict("records")}
    for r in records:
        e = edited_by_stt.get(r["stt"])
        if e:
            if e["CTM"] != r["ctm"]:
                r["ctm"] = e["CTM"]
                r["canhbao"] = (r["canhbao"] + " | CTM đã chỉnh tay.").strip(" |")
            r["danhgia"] = e["Đánh giá"]
            r["ghichu"] = e["Ghi chú"]
            r["canhbao"] = e["Cảnh báo"]

    st.subheader("7. Xuất báo cáo")
    name_case_label = st.radio(
        "Kiểu chữ cột Họ tên / Tên trong file Excel",
        ["Họ tên in hoa", "Họ tên in thường"], index=0, horizontal=True,
        help="In hoa: NGUYỄN THỊ ANH — In thường: Nguyễn Thị Anh (viết hoa chữ cái đầu mỗi từ).",
    )
    name_case = "upper" if name_case_label == "Họ tên in hoa" else "proper"
    if st.button("Tạo file Excel"):
        out_path = "/tmp/BTH_KSK_output.xlsx"
        report_mod.build_report(records, enabled_cols, meta, out_path, name_case=name_case)
        with open(out_path, "rb") as f:
            st.download_button(
                "Tải file Bảng Tổng Hợp (.xlsx)", f,
                file_name=f"BTH_KSK_{nam}_{doi_tuong.replace(' ', '_') or 'baocao'}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        st.success("Đã tạo file. Vui lòng người phụ trách chuyên môn rà soát cột Cảnh báo trước khi dùng chính thức, "
                   "sau đó xóa cột Cảnh báo khi hoàn tất.")


if __name__ == "__main__":
    main()
