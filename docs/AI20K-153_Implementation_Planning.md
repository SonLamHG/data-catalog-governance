# AI20K-153 Implementation Planning

Tài liệu này tổng hợp planning triển khai dự án dựa trên 4 nguồn:

- `AI20K-153_Product_Canvas_v2.md`
- `AI20K-153_Product_Canvas_v2_AI_First_Strategy.md`
- `AI20K-153_Diagram.md`
- `AI20K-153_Technical_Blueprint.md`

Mục tiêu là chuyển từ định hướng sản phẩm sang kế hoạch thực thi rõ ràng trong `6 tuần`, với ưu tiên đúng cho một dự án vừa phải `deploy được`, vừa thể hiện chiều sâu `AI-first`.

## 1. Mục tiêu triển khai

Đến cuối dự án, hệ thống cần đạt được các kết quả sau:

- Có web app hoàn chỉnh, deployed online
- Người dùng đăng nhập và tra cứu catalog được
- Mỗi dataset có:
  - metadata cơ bản
  - sensitivity level
  - AI-readiness score
  - lineage mức cơ bản
- Có governance dashboard
- Có AI hỗ trợ làm giàu metadata và đánh giá readiness

Điểm cần giữ rất rõ:

- `AI-readiness` là core feature
- `semantic search` là phần mở rộng mạnh nếu còn đủ thời gian
- `grounded Q&A`, `lineage suggestion`, `duplicate detection` là stretch goals

## 2. Triết lý triển khai

Với timeline ngắn, project nên đi theo nguyên tắc:

1. `Ship core workflow first`
   - import metadata
   - catalog
   - search
   - sensitivity
   - AI-readiness
   - dashboard

2. `AI phải tạo ra giá trị vận hành`
   - không chỉ gọi model để demo
   - phải có output có cấu trúc, explanation, confidence, review path

3. `Không over-engineer`
   - không microservices
   - không ETL thật
   - không real-time sync
   - không fine-tuning

4. `Mọi thứ phải quy về demo flow`
   - ingest một dataset
   - AI enrich metadata
   - classify sensitivity
   - score AI-readiness
   - hiển thị lineage
   - search được
   - xem dashboard được

## 3. Scope chính thức cho 6 tuần

## 3.1. Core scope bắt buộc

Đây là scope khóa cứng.

### Product core

- Auth và role cơ bản
- Dataset registry
- Search và filter
- Dataset detail page
- Governance dashboard

### AI core

- AI metadata enrichment
- Sensitivity classification có explanation
- AI-readiness scoring có:
  - overall score
  - readiness level
  - blocking gaps
  - recommended actions

### Data core

- CSV/manual metadata import
- Dataset schema storage
- Lineage mức source-to-destination
- Audit trail cơ bản

### Delivery core

- FE và BE chạy được end-to-end
- DB migration ổn định
- Deploy online được

## 3.2. Scope nên có nếu tiến độ tốt

- Semantic search cho catalog
- Readiness review workflow
- Better dashboard widgets
- More polished lineage visualization

## 3.3. Stretch scope

- Grounded Q&A trên catalog
- AI-assisted lineage suggestion
- Duplicate / overlap detection
- Steward copilot

## 4. Các workstream chính

Để triển khai hiệu quả, nên chia dự án thành 5 workstream.

## 4.1. Workstream A: Foundation and Delivery

Bao gồm:

- repo structure
- FE/BE local run
- env config
- DB setup
- CI/CD cơ bản
- deploy pipeline

Mục tiêu:

- tuần đầu phải có khung dự án chạy được
- tránh để deploy trở thành việc dồn vào cuối

## 4.2. Workstream B: Catalog Product Core

Bao gồm:

- dataset model
- list page
- detail page
- import flow
- search và filter

Mục tiêu:

- biến metadata rời rạc thành catalog có thể sử dụng được

## 4.3. Workstream C: AI Intelligence Core

Bao gồm:

- enrichment
- sensitivity classification
- AI-readiness scoring

Mục tiêu:

- đây là phần tạo khác biệt chính của sản phẩm

## 4.4. Workstream D: Governance and Trust

Bao gồm:

- policy/risk flags
- dashboard
- human review path
- audit logging

Mục tiêu:

- đảm bảo AI không hoạt động như “black box không kiểm soát”

## 4.5. Workstream E: Experience and Demo

Bao gồm:

- UI polish
- seed demo data
- demo scenarios
- validation metrics

Mục tiêu:

- biến hệ thống kỹ thuật thành sản phẩm trình bày được

## 5. Dependency map

Các phần phụ thuộc lẫn nhau theo thứ tự này:

1. `Foundation`
   - repo, env, DB, auth skeleton

2. `Catalog core`
   - dataset schema, CRUD/read, import

3. `AI pipeline`
   - enrichment, classification, readiness

4. `Governance + dashboard`
   - hiển thị result, review path, alerts

5. `Semantic / stretch AI`
   - chỉ bắt đầu khi core pipeline đã ổn

Nếu làm ngược thứ tự, team sẽ dễ có AI demo rời rạc nhưng không có product hoàn chỉnh.

## 6. Planning theo phase

## Phase 1: Foundation

Mục tiêu:

- dựng khung kiến trúc
- chốt schema và API contracts
- setup deploy path sớm

Deliverables:

- `frontend/` và `backend/`
- auth skeleton
- DB migration đầu tiên
- dataset/readiness domain model
- local run guide

## Phase 2: Catalog Core

Mục tiêu:

- hoàn thiện import, catalog, search, detail page

Deliverables:

- dataset list
- dataset detail
- import metadata
- search/filter
- lineage hiển thị cơ bản

## Phase 3: AI Core

Mục tiêu:

- đưa AI vào workflow chính

Deliverables:

- metadata enrichment
- sensitivity classification
- AI-readiness scoring
- confidence/explanation output

## Phase 4: Governance and Review

Mục tiêu:

- làm AI output có thể tin cậy và vận hành được

Deliverables:

- review flow
- dashboard
- risk flags
- audit trail

## Phase 5: Demo and Stretch

Mục tiêu:

- làm sản phẩm mượt
- nếu còn thời gian thì thêm AI differentiators

Deliverables:

- semantic search hoặc grounded QA
- polished UI
- demo script
- seeded demo datasets

## 7. Các quyết định kỹ thuật cần khóa sớm

Team nên chốt các quyết định này ngay từ đầu:

- CSV import là nguồn ingest chính cho MVP
- `frontend/` và `backend/` là cấu trúc chính thức
- readiness là first-class module, không gộp mơ hồ vào governance
- AI output phải là structured output
- sensitivity và readiness đều dùng `rules + LLM + human review`
- lineage MVP chỉ làm `source-to-destination`
- semantic search chỉ làm khi core đã ổn

## 8. Risk planning

## 8.1. Risk về scope

Rủi ro:

- làm quá nhiều AI features

Cách xử lý:

- chỉ khóa core AI:
  - enrichment
  - sensitivity
  - readiness

## 8.2. Risk về AI quality

Rủi ro:

- output thiếu ổn định
- hallucination
- sensitivity sai

Cách xử lý:

- structured output
- confidence score
- rules guardrails
- review path

## 8.3. Risk về data quality

Rủi ro:

- dataset tên xấu
- thiếu owner
- thiếu sample/context

Cách xử lý:

- readiness gaps phải phản ánh rõ metadata thiếu
- không cố auto-pass dataset nếu context yếu

## 8.4. Risk về delivery

Rủi ro:

- deploy trễ
- FE và BE lệch contract

Cách xử lý:

- setup deploy từ sớm
- contract qua OpenAPI
- demo environment phải có seed data

## 9. Definition of Done cho từng lớp

## 9.1. Dataset catalog

Done khi:

- import được dataset metadata
- list được datasets
- xem được detail
- filter/search chạy đúng

## 9.2. Sensitivity classification

Done khi:

- dataset có nhãn
- có explanation
- có confidence hoặc review flag

## 9.3. AI-readiness

Done khi:

- có score
- có current level
- có dimension scores hoặc logic theo 5 tầng
- có blocking gaps
- có recommended actions

## 9.4. Dashboard

Done khi:

- có số liệu coverage
- có phân bố sensitivity
- có phân bố readiness
- có risk/policy alerts

## 9.5. Demo

Done khi:

- có URL online
- có seed data
- có luồng demo end-to-end

## 10. Demo flow đề xuất

Demo nên đi theo flow này:

1. Đăng nhập vào hệ thống
2. Import một dataset metadata mới
3. Hệ thống AI:
   - sinh mô tả
   - gợi ý tag
   - classify sensitivity
   - chấm AI-readiness
4. Mở dataset detail để xem:
   - schema
   - owner
   - sensitivity
   - readiness score
   - blocking gaps
   - lineage
5. Tìm lại dataset bằng search/filter
6. Mở governance dashboard để xem coverage và alerts
7. Nếu còn stretch:
   - demo semantic search
   - hoặc demo grounded Q&A

## 11. Kết luận planning

Planning tốt nhất cho dự án này không phải là planning có nhiều ý tưởng nhất, mà là planning:

- ưu tiên đúng `AI-readiness`
- giữ core workflow chắc
- đưa AI vào đúng điểm đau của bài toán
- để stretch features ở cuối, không chen vào làm vỡ tiến độ

Với 6 tuần, chiến lược hợp lý nhất là:

- build core product trước
- làm AI output có giải thích và review path
- ship online sớm
- polish demo ở cuối
