# M2 B+4 Core — Full benchmark runbook & review gate

## 1. Phạm vi và phiên bản

Mục tiêu: xử lý lại 25.000 publication từ corpus M1 đã hoàn tất, lưu riêng output mới và evidence; đối chiếu bốn JSON mỗi publication với M2 chính thức cũ. Không crawl lại, không thay đổi data labeling, HF dataset hoặc M3. Không cần API key/proxy. Đây là benchmark phiên bản candidate sau tích hợp, không phải controlled timing comparison 25.000 bài với baseline.

- Baseline đã review: `m2/bib-dung` @ `3a68993f6ca3c011d9c98d632ef2fa8d0f9e2789`.
- Main đã review: `6e387ff1fa707ce8c450b810b0528defbcffff25` (handtyped refs).
- Candidate: `m2/bib-opt-plus-core`, commit tích hợp do script finalization xác nhận. Không lấy HEAD động của branch làm đầu vào. Source hashes được kiểm tra khi chạy notebook.
- Xem `docs/m2_bib_core_validation.md` để biết thiết kế, kết quả trước tích hợp, giới hạn. Cache thử nghiệm không có trong core.

## 2. Bàn giao và quyền truy cập

Người tích hợp chạy finalization trên Windows, gửi evidence để review. Chỉ sau khi có `INTEGRATED_PUSHED_REVIEW_REQUIRED` và remote SHA khớp mới chia sẻ `m2_full_core_benchmark_ready.ipynb` cho team. Notebook template trong `src/notebooks/m2_full_core_team_template.ipynb` chứa placeholder `__PINNED_COMMIT__`; không chạy trực tiếp template. Người chạy không cần máy Windows hoặc workspace của người phát triển. Cần truy cập repo GitHub và Google Drive chung. Repo theo đề là public; nếu clone không được, báo người quản lý repo, không dán token vào notebook/log.

Đề nghị runner hoặc người quản lý Drive lưu READY notebook, bản runbook và link PR ở `group11-arxiv-project-data/benchmark_ms2_bplus_core_review/` để cả nhóm dễ tìm. Nếu thư mục mới chưa tồn tại, tạo hai thư mục đúng tên hoặc để runner tạo tự động. Chỉ người có quyền ghi mới chạy được. Chưa có thao tác tạo thư mục trên Drive từ script Windows.

## 3. Cấu trúc Drive

```text
group11-arxiv-project-data/
  benchmark_ms1_main/                       # nguồn chỉ đọc
    Quan_2605-12338_2605-17337/
    Thu_2512-13231_2512-18230/
    Bao_2604-05535_2604-10534/
    Phat_2601-13156_2601-18155/
    Tram_2511-21709_2512-03230/
  benchmark_ms2_main/                       # output chính thức cũ, chỉ đọc
    Quan_m2.tar.gz ... Tram_m2.tar.gz
  benchmark_ms2_bplus_core/<commit>/full_v1/
    <range>/<attempt>/parsed_tables.tar.gz  # corpus/<folder>/parsed, tables/
  benchmark_ms2_bplus_core_review/
    m2_full_core_benchmark_ready.ipynb        # team upload bản READY
    <commit>/full_v1/
      sessions/<session>/                   # environment, dependencies, tests, hashes
      <range>/completed.json                # marker chỉ tạo khi output đã copy & hash
      <range>/<attempt>/                    # stage.json, coverage, logs, hashes, comparison, audit
      reviews/<session>/                    # full_summary và evidence ZIP
```

Không overwrite archive cũ. Mỗi attempt và session dùng UTC timestamp. Chỉ một người duy nhất chạy toàn bộ 25.000 bài, một runtime tại một thời điểm; không chia range cho nhiều người (không có distributed lock). Giữ nguyên commit, RUN_LABEL và workers=2 khi resume. Không thay đổi nguồn M1/M2 trong lúc chạy. Archive output chưa được team phê duyệt không được dùng làm input M3.

## 4. Hướng dẫn runner (Colab)

1. Mở READY notebook trên Colab, đăng nhập tài khoản có quyền đọc/ghi Drive. Nếu thư mục nhóm nằm ở Shared with me, thêm shortcut vào MyDrive hoặc cấu hình đường dẫn mount chính xác. Không copy hoặc di chuyển dữ liệu cũ nếu chưa được phép.
2. Runtime → Change runtime type → Hardware accelerator: None. Chọn CPU; GPU/TPU không giúp parser này. Kiểm tra free disk cho một range giải nén, output và archive tạm.
3. Cell 1: `MODE="RUN"`, `RUNNER="<mã thành viên>"`, `RANGES=("Quan", "Thu", "Bao", "Phat", "Tram")` cố định, `CPU_ONLY_CONFIRMED=True`. Giữ nguyên `COMMIT`, `WORKERS=2`, `RUN_LABEL="full_v1"` và `DRIVE_ROOT` nếu đúng. Không chỉnh RANGES. Notebook tự chạy tuần tự cả năm range, không cần thao tác giữa các range.
4. Cell 2 mount Drive, kiểm tra snapshot, tên M1 và M2 cũ. Nếu thiếu snapshot, dừng để xác minh. Chỉ bật `ALLOW_DIRECTORY_COPY=True` nếu team đã xác nhận corpus và manifest hoàn chỉnh; phương án này chậm và không thay đổi nguồn.
5. Cell 3 nạp hàm. Cell 4 clone và checkout đúng commit, cài requirements, xác minh sáu hash, ghi môi trường và chạy test. Dự kiến 249 tests = 227 core + 22 handtyped refs; một test timing có thể retry đúng một lần nếu là lỗi duy nhất. Không bỏ qua lỗi correctness hoặc skip test.
6. Cell 5 định nghĩa range runner. Cell 6 chạy toàn bộ năm range tuần tự. Mỗi range kiểm tra 5.000 ID và đầu/cuối range, 20.000 hash cũ; tạo bản sao trên local Colab; chạy `src/benchmark_m2.py --force --workers 2`, export tables, đối chiếu output, lưu audit archive nếu khác. Sau khi copy và xác minh SHA-256 archive mới, kiểm tra log/hash và ghi `completed.json`. In tiến độ cộng dồn, ghi `run_progress.json` và `stage.json` theo attempt. Nếu có lỗi thông thường thì dừng vòng lặp và vẫn chạy cell 7–8 để lưu evidence khi dùng Run all. Không xóa Drive input.
7. Cell 7 tổng hợp các range đã hoàn thành. `INCOMPLETE_REVIEW_REQUIRED` là bình thường khi chưa đủ năm. Cell 8 đóng gói evidence (chỉ log, hash, manifest, summary); archive lớn giữ trên Drive. Có thể bật `DOWNLOAD_EVIDENCE=True` để tải ZIP. Gửi đường dẫn review cho team.
8. Nếu runtime mất kết nối: mở READY notebook, giữ commit, label, cấu hình và chạy từ đầu. Checkpoint đã hoàn thành được xác minh và bỏ qua; range đang dở chạy lại với attempt mới. Không resume từng publication. Nếu checkpoint báo invalid, dừng và báo reviewer; không xóa marker hoặc ghi đè dữ liệu. Nếu chỉ có lỗi benchmark, log stdout đã được ghi vào Drive; log chi tiết local có thể mất khi runtime bị hủy đột ngột.

| Range | ID đầu–cuối | Số publication |
|---|---|---:|
| Quan | 2605.12338–2605.17337 | 5.000 |
| Thu | 2512.13231–2512.18230 | 5.000 |
| Bao | 2604.05535–2604.10534 | 5.000 |
| Phat | 2601.13156–2601.18155 | 5.000 |
| Tram | 2511.21709–2512.03230 | 5.000 |

Các ID được lấy từ manifest M1 và so khớp chính xác với tập đường dẫn official. Không tự tạo ID giả cho range qua tháng.

## 5. Reviewer tổng hợp và tiêu chí nghiệm thu

Mở cùng READY notebook, cell 1 đặt `MODE="REVIEW"`, `RUNNER="<reviewer>"`, giữ nguyên `RANGES` cố định, giữ nguyên commit/label. Chạy cell 1–3 rồi 7–8 (hoặc toàn bộ; 4–6 không chạy benchmark). Reviewer xác minh checkpoint, archive SHA-256, 25.000 ID unique, 100.000 hash (bốn JSON/paper), các log đầy đủ. Cell 7 tạo `reviews/<session>/full_summary.json`. Không có marker giả cho range thất bại.

| Trạng thái | Xử lý |
|---|---|
| FULL_PASS_REVIEW_REQUIRED | Đủ 25.000 ID và hash khớp; vẫn review schema, logs và downstream |
| DIFFERENCES_REVIEW_REQUIRED | Đủ range, có hash khác; audit before/after |
| INCOMPLETE_REVIEW_REQUIRED | Thiếu range; chạy range còn thiếu |
| INVALID_REVIEW_REQUIRED | Marker/file/hash/coverage không hợp lệ; dừng và điều tra |

Audit khác biệt: mỗi `changed_outputs.zip` chứa `official/` và `candidate/` cùng đường dẫn. Kiểm tra arXiv ID, version/citation key, trường đổi, nguồn TeX/BibTeX gốc, lý do (cycle, inline literal, handtyped refs hoặc regression). Không tự động chấp nhận mọi thay đổi. Kiểm tra các bảng Parquet, schema, uniqueness, khóa liên kết elements/hierarchy/bibtex; verify dữ liệu M3 (candidates, labels, features, predictions, HF export) trước khi chuyển nguồn. So khớp bốn JSON không thay thế kiểm tra schema hay M3. Nếu regression: giữ M2 cũ, mở issue, sửa riêng và chạy lại bằng commit/label mới.

## 6. Cách đọc số liệu và báo cáo

Wall time của `benchmark_m2.py` bao gồm pipeline và export, không bao gồm restore, hash compare và copy archive sau benchmark. Tổng thời gian các range độc lập không phải elapsed time của một job liên tục 25.000 bài; không bao gồm restore, hash/copy, các khoảng dừng hoặc restart. Session có thể khác CPU, RAM và tải hệ thống. Parse time là tổng thời gian từng paper; có thể lớn hơn wall time do multiprocessing. RSS là tổng RSS cây tiến trình lấy mẫu 0,5 giây (shared pages có thể tính trùng, bỏ sót transient peak). Peak corpus là max các range, không phải RAM đồng thời của cả năm máy. Disk sampling 30 giây; không phải peak tuyệt đối. Logs có `performance_log_m2.csv`, samples và summary; giữ số đo gốc, không bịa CPU utilization nếu wrapper không xuất metric đó. Parquet bytes là dung lượng cuối, không phải disk peak. P95/P99 tính trên từng range; không trung bình percentile để suy ra percentile toàn corpus. Không kết luận speedup full 25.000 bài nếu chưa chạy baseline cùng điều kiện.

Jupyter Book: tạo bảng/biểu đồ từ evidence CSV/JSON theo yêu cầu compile tự động, ghi commit, range, workers, environment và giới hạn. Không ghi số liệu chưa có. Sau audit, team mới quyết định merge PR và cập nhật dữ liệu downstream.

## 7. Checklist review PR (trước merge chính thức)

- [ ] Commit candidate và main ancestor đúng; diff chỉ gồm parser, tests, docs, notebook đã review.
- [ ] 249 unit tests sau tích hợp trên Windows và Colab; log retry timing (nếu có) được giữ lại.
- [ ] Full summary đủ 5 range, 25.000 ID unique, 100.000 hashes; không có invalid range.
- [ ] Các archive mới và evidence ở hai thư mục tách biệt; baseline không bị ghi đè.
- [ ] Audit khác biệt hoặc ghi rõ không có; validate schema/khóa liên kết và M3 impact.
- [ ] Review số liệu hiệu năng và giới hạn; cập nhật Jupyter Book.
- [ ] Team phê duyệt merge và chuyển nguồn dữ liệu (nếu cần). Không tự động merge hoặc xóa baseline.
