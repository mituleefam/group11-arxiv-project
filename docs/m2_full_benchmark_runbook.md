# Bàn giao benchmark M2 B+4 Core — READY v2

## Phiên bản được chạy
- Repository: `mituleefam/group11-arxiv-project`, branch tích hợp `m2/bib-opt-plus-core`.
- Commit cố định: `607d56c9817fca67eb742a63174888e0aef5a974`.
- Evidence STEP 29R xác nhận 227/227 test trước merge, 249/249 test sau merge, remote SHA trùng commit và working tree sạch.
- Notebook v2 sửa quy trình lưu benchmark, không thay đổi parser hoặc commit được đo. Notebook chính thức để review: `src/notebooks/m2_full_core_benchmark_ready_v2.ipynb`. Template v1 được thay thế; không sử dụng bản v1. Commit chứa notebook/tài liệu có thể mới hơn commit code được pin ở trên.

## Người chạy (một runner duy nhất)
1. Chỉ chạy sau khi team review và đồng ý trên PR. Mở [notebook READY v2](../src/notebooks/m2_full_core_benchmark_ready_v2.ipynb) từ branch review bằng Colab. Chọn runtime CPU (Hardware accelerator: None).
2. Điền `RUNNER`, đặt `CPU_ONLY_CONFIRMED=True`. Giữ `WORKERS=2`, `MODE="RUN"`, `RUN_LABEL="full_v2"`, commit và thứ tự 5 range. Chỉ sửa `DRIVE_ROOT` nếu đường dẫn mount thực tế khác.
3. Xác nhận quyền đọc M1, M2 cũ và quyền ghi thư mục nhóm. Bấm Run all. Không cần proxy, API key hay crawl lại. Chỉ dùng một runtime cho cùng commit/label.
4. Theo dõi các bước preflight (249 test), restore, parse/export từng range, validate, reference_stats, statistics, compare, archive, checkpoint.
5. Sau khi đủ năm range, notebook đọc archive mới, gộp 3 bảng bằng `pipeline_m2.py --export-only` dưới `benchmark.py`, kiểm tra số hàng, tạo group report, dữ liệu Book và checkpoint merge.
6. Chờ `FINAL RESULT` và kiểm tra đường dẫn evidence trên Drive. Nếu có lỗi, giữ log và gửi ZIP review; không tự sửa/xóa checkpoint. Nếu bị ngắt runtime, mở lại notebook với cùng label và Run all. Các range có checkpoint hợp lệ sẽ được skip; range hoặc bước merge dở sẽ làm lại. Có thể dùng `MODE="REVIEW"` chỉ để đọc kết quả đã có.

## Đầu ra tương thích benchmark cũ
Tại `group11-arxiv-project-data/benchmark_ms2_bplus_core/<commit>/full_v2/`:
- `Quan_m2.tar.gz`, `Thu_m2.tar.gz`, `Bao_m2.tar.gz`, `Phat_m2.tar.gz`, `Tram_m2.tar.gz`.
- Mỗi archive có `corpus/*/parsed/`, `logs/`, `tables/`, `m2_done.json`. Bốn JSON được hash đối chiếu; `gathering.json` cũng được lưu để thống kê và xuất Book.
- `_merged/tables/`: 3 bảng Parquet `elements`, `hierarchy`, `bibtex`, cùng `tables.json`.
- `_merged/export_logs/`: performance summary và samples của phép đo export-only.
- `_merged/group_report/`: `group_benchmark_m2.csv`, `group_benchmark_m2.json`.
- `_merged/{Quan,Thu,Bao,Phat,Tram}_m2_done.json`.

Tại `group11-arxiv-project-data/benchmark_ms2_bplus_core_review/<commit>/full_v2/`:
- `sessions/`, các thư mục range với `completed.json`, SHA-256, log và changed_outputs.zip nếu có khác biệt.
- `merge_attempts/<attempt>/book_data_m2/`: dữ liệu từ `export_report_data_m2.py` cho Jupyter Book, chưa cập nhật book chính thức.
- `merged_completed.json`: checkpoint của kết quả gộp, gắn với 5 archive SHA-256.
- `reviews/<session>/full_summary.json` và evidence ZIP.

## Tiêu chí review
- Đủ 25.000 ID duy nhất, 100.000 JSON đối chiếu, 0 publication lỗi, validation không có FAIL.
- `group_report` đầy đủ và group completeness là `complete`; số hàng từng bảng gộp bằng tổng 5 range và bằng số hàng metadata Parquet.
- So sánh output cũ/mới; audit mọi khác biệt trước khi chấp thuận sử dụng cho M3.
- Kiểm tra archive/checkpoint SHA-256; review môi trường CPU, worker, wall time, RSS từng range và phép đo export.
- Không dùng tổng thời gian các range độc lập để khẳng định speedup toàn corpus; không tính restore, validation, reference statistics, copy archive vào thời gian benchmark parse/export.
- Không ghi đè `benchmark_ms2_main`, không thay nguồn M3, không cập nhật Hugging Face hoặc Jupyter Book chính thức nếu chưa được team duyệt.

## Giới hạn và kiểm chứng trước bàn giao
Notebook đã được kiểm tra cú pháp/nbformat, xác minh template READY gốc theo hash Windows (CRLF), kiểm tra extraction chọn lọc và phát hiện file thay đổi bằng checkpoint hash trên fixture. Chưa chạy end-to-end trên Colab với 25.000 bài. Phải đủ dung lượng local cho parsed của cả 5 range và Parquet gộp, không cần khôi phục toàn bộ source M1 ở bước merge. Checkpoint theo range và merge, chưa hỗ trợ resume từng publication. Các quyền ghi Drive và dung lượng thực tế cần được kiểm tra khi chạy. Việc kiểm tra cú pháp và fixture không thay thế cho validation end-to-end. Không merge PR hoặc chuyển nguồn dữ liệu chỉ vì notebook đã được commit.

## Quy trình review trước khi chạy và sau khi chạy
1. Người tích hợp push các thay đổi notebook và docs lên `m2/bib-opt-plus-core`; mở PR vào `main` (không merge).
2. Team review diff parser/tests, quy tắc cycle/inline recovery, kết quả 249 tests sau merge, notebook, quyền Drive và kế hoạch benchmark. Ghi nhận đồng ý chạy candidate trên PR.
3. Một runner duy nhất chạy đủ 5 range, gửi đường dẫn output và evidence. Không chạy hai runtime đồng thời cùng commit/label; notebook không có distributed lock.
4. Team review evidence, audit output khác biệt, kiểm tra downstream; chỉ khi đạt mới quyết định merge PR/chuyển dữ liệu. Không tự động thay nguồn M3.

## Range và cách resume chi tiết
| Range | ID đầu–cuối | Số publication |
|---|---|---:|
| Quan | 2605.12338–2605.17337 | 5.000 |
| Thu | 2512.13231–2512.18230 | 5.000 |
| Bao | 2604.05535–2604.10534 | 5.000 |
| Phat | 2601.13156–2601.18155 | 5.000 |
| Tram | 2511.21709–2512.03230 | 5.000 |

Các ID được lấy từ manifest M1 và so khớp chính xác với tập đường dẫn official. Không tự tạo ID giả cho range qua tháng.

Nếu lỗi preflight, dừng trước parse; gửi log trong `sessions/`. Nếu lỗi range, giữ nguyên `completed.json` của các range đã hoàn thành, gửi `stage.json` và `error.txt` của attempt lỗi. Khi runtime bị hủy, Run all với commit/label cũ; chỉ range chưa có checkpoint hợp lệ mới chạy lại. Nếu marker có nhưng sai hash, dừng để reviewer điều tra; không xóa marker. Khi merge lỗi, giữ 5 checkpoint và chạy lại cùng label. Nếu thiếu ổ local ở bước merge, dùng runtime có đủ ổ và resume; không cần khôi phục M1. `MODE="REVIEW"` không parse hoặc export lại. Không sửa file benchmark cũ hoặc đổi `RUN_LABEL` để né lỗi.

| Trạng thái cuối | Hành động |
|---|---|
| FULL_PASS_REVIEW_REQUIRED | Đủ coverage, hash khớp, merge hoàn tất; tiếp tục review schema/downstream. |
| DIFFERENCES_REVIEW_REQUIRED | Đủ coverage và merge; audit từng khác biệt trước khi sử dụng. |
| INCOMPLETE_REVIEW_REQUIRED | Kiểm tra log, resume phần chưa hoàn thành. |
| INVALID_REVIEW_REQUIRED | Dừng; điều tra marker/hash/coverage. |

Audit khác biệt: đọc `changed_outputs.zip` chứa `official/` và `candidate/`, đối chiếu ID/version/key, trường đổi, nguồn TeX/BibTeX, quy tắc cycle/inline hoặc handtyped refs. Kiểm tra schema, uniqueness và khóa liên kết elements/hierarchy/bibtex; verify candidates, labels, features, predictions và HF export của M3 trước chuyển nguồn. Không tự động công nhận khác biệt là hợp lệ.

## 6. Cách đọc số liệu và báo cáo

Wall time của `benchmark_m2.py` bao gồm pipeline và export, không bao gồm restore, hash compare và copy archive sau benchmark. Tổng thời gian các range độc lập không phải elapsed time của một job liên tục 25.000 bài; không bao gồm restore, hash/copy, các khoảng dừng hoặc restart. Session có thể khác CPU, RAM và tải hệ thống. Parse time là tổng thời gian từng paper; có thể lớn hơn wall time do multiprocessing. RSS là tổng RSS cây tiến trình lấy mẫu 0,5 giây (shared pages có thể tính trùng, bỏ sót transient peak). Peak corpus là max các range, không phải RAM đồng thời của cả năm máy. Disk sampling 30 giây; không phải peak tuyệt đối. Logs có `performance_log_m2.csv`, samples và summary; giữ số đo gốc, không bịa CPU utilization nếu wrapper không xuất metric đó. Parquet bytes là dung lượng cuối, không phải disk peak. P95/P99 tính trên từng range; không trung bình percentile để suy ra percentile toàn corpus. Không kết luận speedup full 25.000 bài nếu chưa chạy baseline cùng điều kiện.

Jupyter Book: tạo bảng/biểu đồ từ evidence CSV/JSON theo yêu cầu compile tự động, ghi commit, range, workers, environment và giới hạn. Không ghi số liệu chưa có. Sau audit, team mới quyết định merge PR và cập nhật dữ liệu downstream.

## Checklist PR
- [ ] Review code, test, notebook READY v2 và runbook; thống nhất một runner trước benchmark.
- [ ] Sau khi chạy: 249 unit tests trên Linux, đủ 25.000 ID và 100.000 hash; không có range invalid, không validation FAIL.
- [ ] Kiểm tra 5 archive, `_merged` và book data; review group completeness, schema và số dòng Parquet.
- [ ] Audit mọi khác biệt, đánh giá M3, review số liệu hiệu năng và cập nhật Book.
- [ ] Team duyệt merge và chuyển nguồn (nếu cần); giữ nguyên baseline.
