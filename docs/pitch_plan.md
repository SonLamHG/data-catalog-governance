# Pitch Plan: AI Data Catalog & Governance Platform

> Framework áp dụng từ: *Pitch Sản Phẩm AI — Bán Niềm Tin, Không Bán Công Nghệ*

---

## 1. One-Liner

> Chúng tôi giúp **doanh nghiệp e-commerce** kiểm soát toàn bộ tài sản dữ liệu bằng **nền tảng AI tự động catalog, phân loại độ nhạy và đánh giá AI-readiness**, thay vì **quản lý metadata thủ công, phân tán qua email và spreadsheet**.

| Câu hỏi | Trả lời |
|---|---|
| Ai là khách hàng? | Doanh nghiệp e-commerce (Data Engineer, IT Admin, CIO) |
| Họ muốn kết quả gì? | Kiểm soát toàn bộ tài sản dữ liệu |
| Bạn giúp bằng cách nào? | Nền tảng AI tự động catalog + classify + assess |
| Cách cũ kém ở đâu? | Metadata thủ công, phân tán, không có governance |

---

## 2. Hook

> **Pain Hook:** Tìm một dataset đúng để chạy AI pipeline tốn 2–5 ngày email qua lại giữa các team. Trong khi đó, dữ liệu PII của khách hàng đang nằm ở nơi không ai biết — và không ai chịu trách nhiệm.

---

## 3. Problem

### Ai đang gặp khó?

Data Engineer, Data Steward, và IT Admin tại doanh nghiệp e-commerce quy mô 200–2.000 nhân viên — những người đang vận hành từ 6 hệ thống dữ liệu trở lên (OMS, PIM, CRM, HR, Inventory, Finance).

### Nỗi đau là gì?

| Vấn đề | Hậu quả |
|---|---|
| Dữ liệu phân mảnh trên 6+ hệ thống, không có catalog | Không biết dataset nào tồn tại, ai sở hữu |
| Tìm dataset đúng mất 2–5 ngày email/Slack | AI/ML pipeline bị block, dự án trễ |
| Không phân loại độ nhạy — PII không được bảo vệ | Rủi ro compliance, lộ dữ liệu khách hàng |
| Không có data lineage, không audit trail | Không thể chứng minh tuân thủ ISO/GDPR |
| Metadata quá thưa, thiếu nhất quán | Dữ liệu không thể đưa vào AI training |

### Cách cũ tệ ra sao?

- Excel/Google Sheet cập nhật tay → lỗi thời sau 1 tuần
- Tìm dataset qua Slack/email → không có kết quả đảm bảo
- Classification thủ công → không đồng nhất, sót PII
- Không có hệ thống nào cho biết dataset có "sẵn sàng cho AI" chưa

---

## 4. Solution

### Tương lai lý tưởng là gì?

Một Data Engineer mở catalog, gõ tên domain, thấy ngay toàn bộ datasets liên quan — với metadata đầy đủ, sensitivity level rõ ràng, AI-readiness score cụ thể, và lineage từ nguồn đến đích. Tất cả trong dưới 60 giây, không cần hỏi ai.

### Sản phẩm tạo ra tương lai đó thế nào?

**Auto-Discovery & Catalog**
- Ingest CSV/connectors → AI tự động sinh business description, tags, owner suggestions
- Full-text search + filter (source system, sensitivity, readiness level, owner)

**AI-Powered Sensitivity Classification**
- 4 cấp: Public → Internal → Confidential → Restricted
- Hybrid pipeline: rule engine (ISO/IEC 27701 PII signals) + GPT-4o-mini reasoning
- 100% accuracy trên test set, 100% PII recall

**AI-Readiness Assessment**
- 5 tầng: Findable → Understandable → Accessible → Trustworthy → Safe
- Blocking gaps + actionable recommendations cho từng dataset
- First-class metric — chưa có tool nào trên thị trường làm điều này

**Governance & Compliance**
- Data lineage tracking (source-to-destination visualization)
- Policy violation detection & alerts
- RBAC (admin/steward/viewer) + full audit log
- ISO/IEC 27001/27701 compliance mapping, DPIA support

---

## 5. Demo Script (60 Giây)

| Bước | Kịch bản |
|---|---|
| **Nhân vật & vấn đề** | Minh — Data Engineer cần dataset khách hàng để train churn prediction model. Trước đây: gửi email cho 3 team, chờ 3 ngày, vẫn không biết dữ liệu có PII không. |
| **Sự can thiệp** | Minh mở AI Data Catalog, gõ "customer transaction", thấy ngay 4 datasets từ OMS và CRM — với owner, sensitivity level, và AI-readiness score. |
| **Khoảnh khắc Aha** | Dataset `customer_orders_2024` có readiness score 4/5 (Trustworthy), sensitivity = Confidential, PII flagged. Minh thấy ngay: dữ liệu đủ tốt để dùng, nhưng cần mask PII trước khi train. Toàn bộ trong 45 giây, không email nào được gửi. |
| **Lợi thế / Moat** | AI-Readiness là metric Minh không thể lấy từ bất kỳ tool nào khác. Rule engine + LLM hybrid đảm bảo không bỏ sót PII — deterministic safety, không đoán mò. |

---

## 6. Market Opportunity

| Layer | Ước tính |
|---|---|
| TAM | Data governance & catalog market: **$5.28B** (2024), CAGR 22% |
| SAM | E-commerce enterprise SEA + VN có 200+ datasets, đang scale AI: **~$300M** |
| SOM | 50 doanh nghiệp e-commerce tier-1/tier-2 tại VN trong 18 tháng đầu |

**Tại sao bây giờ?**
- Làn sóng AI adoption buộc doanh nghiệp phải có dữ liệu sạch và có kiểm soát
- Nghị định 13/2023/NĐ-CP (bảo vệ dữ liệu cá nhân) tạo compliance pressure ngay lập tức
- Các tool toàn cầu (Collibra, Alation) quá phức tạp và đắt cho SME tại SEA

---

## 7. Business Model

| Mô hình | Chi tiết |
|---|---|
| **SaaS subscription** | Theo số datasets + user seats (monthly/annual) |
| **Starter** | Đến 50 datasets, 5 users — phù hợp SME |
| **Professional** | Đến 500 datasets, 20 users + compliance reports |
| **Enterprise** | Unlimited + custom connectors + SLA + onboarding |
| **One-time** | Enterprise onboarding & data migration consulting fee |

Ai trả tiền: IT Admin / CTO / Head of Data ra quyết định mua. Data Engineer & Steward là người dùng hàng ngày.

---

## 8. Traction & Proof

| Chỉ số | Kết quả |
|---|---|
| Sensitivity classification accuracy | **100%** (30-case labeled test set) |
| PII recall | **100%** (target ≥95% — vượt) |
| Classification latency P95 | **6.2ms** (rule engine), 6.2s (LLM path) |
| Catalog coverage sau onboarding | **+100%** (0% → 100% trong 1 session) |
| Datasets có PII risk được phát hiện | **42.9%** (6/14 datasets) — risk không ai biết trước |
| AI-Readiness assessment variance | **0** — deterministic, reproducible trên 10 runs |
| Deployed MVP | Vercel (frontend) + Render (backend), Swagger docs live tại `/docs` |

> Bằng chứng đắt nhất: **42.9% datasets có PII risk** — con số này thường là 0% theo nhận thức của team data trước khi dùng tool.

---

## 9. Moat (Lợi Thế Cạnh Tranh)

| Lợi thế | Giải thích |
|---|---|
| **AI-Readiness là first-class metric** | Không tool nào trên thị trường (Collibra, Alation, DataHub) có scoring 5-tầng cho ML readiness |
| **Hybrid rules + LLM** | Rule engine xử lý PII detection deterministically; LLM chỉ bổ sung semantic context — không thể hallucinate PII |
| **E-commerce domain knowledge** | Classification signals được calibrate theo schema e-commerce (OMS, PIM, CRM) — general-purpose tool không có |
| **ISO/IEC 27001/27701 built-in** | Compliance mapping baked into data model, không phải add-on |
| **Audit trail & lineage từ đầu** | Không cần integrate thêm tool; governance là core, không phải feature |

---

## 10. Team

| Vai trò | Tên | Background |
|---|---|---|
| _(Điền theo đội thực tế)_ | | |
| | | |

> Gợi ý khi present: nhấn vào lý do **đội này** hiểu bài toán hơn bất kỳ ai — kinh nghiệm thực chiến với dữ liệu e-commerce, đã từng bị burn bởi chính vấn đề này.

---

## 11. Roadmap

| Giai đoạn | Mục tiêu | Timeline |
|---|---|---|
| **Now (MVP)** | Catalog + Classification + AI-Readiness + RBAC, deployed | Hoàn thành |
| **Next (0→1)** | 3–5 paying pilot customers, connector cho Shopify/Lazada | Q3 2026 |
| **Scale** | Multi-tenant SaaS, automated connector marketplace, compliance dashboard cho VN Nghị định 13 | Q1 2027 |
| **Vision** | Trở thành data trust layer cho mọi AI pipeline của doanh nghiệp SEA | 2028+ |

---

## 12. Ask

> Chúng tôi cần **[seed funding / strategic investor / enterprise pilot customer]** để đạt **[3 paying customers với MRR $X / product-market fit signal]** trong **[6 tháng tới]**.

Cụ thể hơn (điền theo ngữ cảnh pitch):

- **Investor pitch:** "Chúng tôi cần $[X]K để hire 1 sales engineer và 1 connector dev, đạt 5 paying customers và $15K MRR trong 9 tháng."
- **Demo day / accelerator:** "Chúng tôi cần mentorship từ người có network trong data & compliance space tại VN/SEA, và kết nối với 3 e-commerce enterprise tier-1 để làm pilot."
- **Enterprise pilot:** "Chúng tôi cần cam kết 3 tháng pilot với [tên công ty] trên 50–100 datasets thực tế, để validate business value và build case study."

---

## 13. Slide Deck Outline (Sequoia Framework)

| # | Slide | Nội dung |
|---|---|---|
| 1 | **Purpose** | One-liner định vị (Section 1 ở trên) |
| 2 | **Problem** | Pain Hook + 3 nỗi đau lớn nhất với số liệu thực |
| 3 | **Customer** | Chân dung Data Engineer / IT Admin — 1 ngày làm việc điển hình |
| 4 | **Solution** | 4 capability chính, mỗi cái 1 bullet, không giải thích kỹ thuật |
| 5 | **Product / Demo** | Kịch bản demo 60 giây (Minh + churn model) |
| 6 | **Market** | TAM/SAM/SOM + tại sao bây giờ (Nghị định 13 + AI wave) |
| 7 | **Business Model** | 3 tier pricing, ai trả tiền, payback period ước tính |
| 8 | **Traction** | 3–4 số liệu đắt nhất từ benchmark, deployed MVP |
| 9 | **Competition** | Landscape map: Collibra/Alation (too big) vs. DataHub (open-source, no AI-readiness) vs. chúng tôi |
| 10 | **Team** | Ảnh + 1 câu background + lý do team này thắng |
| 11 | **Roadmap** | 3 milestone, timeline rõ ràng |
| 12 | **Ask** | Số tiền / nguồn lực + mục tiêu + timeline (1 slide, 1 ask) |

---

## 14. Pre-Flight Checklist

Trước khi bước vào phòng pitch, kiểm tra:

- [ ] Người nghe hiểu sản phẩm làm gì trong 30 giây đầu không?
- [ ] One-liner có trả lời đủ: ai, kết quả gì, bằng cách nào, thay vì gì không?
- [ ] Hook có đủ đau và có thật không? (có số liệu cụ thể không?)
- [ ] Demo tập trung vào khoảnh khắc "aha" (45 giây), không walkthrough tính năng?
- [ ] Traction có số thật từ benchmark — không phải số tự ước tính?
- [ ] Rõ **ai trả tiền, bao nhiêu, tại sao** chưa?
- [ ] Ask cụ thể: [nguồn lực] + [mục tiêu] + [thời gian] đủ 3 phần?
- [ ] Đã cắt toàn bộ jargon: LLM, RAG, agent, vector DB... nói sau outcome, không trước?
- [ ] Slide deck ≤ 12 slides, không có slide nào > 5 bullet points?
- [ ] Demo đã chạy thử live ≥ 2 lần không bị lỗi?

---

## 15. Câu Kết Để Ghi Nhớ

> "Pitching is not about raising money. It's about raising belief."

Mọi slide, mọi số liệu, mọi câu trong demo đều phục vụ một mục tiêu duy nhất: làm người nghe **tin** rằng bài toán có thật, giải pháp có giá trị, và đội này sẽ làm được.

---

*Nguồn framework: `docs/tong_hop_pitch_san_pham_ai.md`*
