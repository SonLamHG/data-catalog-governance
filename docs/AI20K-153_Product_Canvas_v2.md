AI AGENT BUILDER

TRAINING PROGRAM

**AI20K-153**

Quản Trị Dữ Liệu & Catalog Sẵn Sàng AI

Tài liệu tổng quan đề tài & Product Canvas

Lĩnh vực: Hạ tầng Dữ liệu & Nền tảng | Kỹ thuật: Text / LLM Agent

Max teams: 3 | Yêu cầu: Web/App hoàn chỉnh, deployed online

E-Commerce Corp — 2026

# 1. Tổng quan đề tài

## 1.1. Bối cảnh & đặt vấn đề

Trong môi trường e-commerce hiện đại, dữ liệu được sinh ra từ hàng chục hệ thống khác nhau: hệ thống quản lý đơn hàng (OMS), hệ thống quản lý sản phẩm (PIM), quản lý nhân sự (HR), tài chính, kho vận, marketing, CRM, và nhiều hơn nữa. Mỗi hệ thống hoạt động độc lập, tạo nên một hệ sinh thái dữ liệu phân mảnh (fragmented data landscape).

Hệ quả là không ai có cái nhìn toàn cảnh về tài sản dữ liệu của công ty. Khi một đơn vị cần dữ liệu từ đơn vị khác, họ thường phải gửi email hỏi, chờ nhiều ngày, và thậm chí không biết dữ liệu đó có tồn tại hay không. Đây là trở ngại lớn khi công ty muốn ứng dụng AI/ML vào vận hành và tối ưu kinh doanh.

## 1.2. Phát biểu bài toán

Công ty e-commerce sở hữu hàng trăm data assets nhưng thiếu một hệ thống catalog thống nhất. Cụ thể:

- Không biết data nào ở đâu, ai sở hữu, được cập nhật lần cuối khi nào
- Không phân loại được mức độ nhạy cảm (sensitivity level) của từng dataset
- Không theo dõi được data lineage — dữ liệu đến từ nguồn nào, đã qua những bước xử lý gì
- Governance policies không được enforce nhất quán giữa các hệ thống

## 1.3. Giải pháp đề xuất

Xây dựng một AI Agent có khả năng:

- Catalog toàn bộ data assets — tự động quét các hệ thống nguồn, sinh metadata bằng LLM
- Classify sensitivity — phân loại tự động theo 4 cấp: Public, Internal, Confidential, Restricted
- Document lineage — ghi lại chuỗi biến đổi từ nguồn đến đích
- Enforce governance policies — tự động cảnh báo khi có vi phạm truy cập hoặc sử dụng sai quy định

Sản phẩm cuối cùng là một web application hoàn chỉnh, deployed online, có hệ thống đăng nhập và phân quyền, giao diện UI/UX chuyên nghiệp.

## 1.4. Khái niệm cốt lõi

### 1.4.1. Data Catalog

Data catalog là hệ thống đăng ký và quản lý metadata của tất cả data assets trong tổ chức. Tương tự như thư viện có thẻ tra cứu cho mỗi cuốn sách, catalog lưu lại thông tin về mỗi dataset: tên, mô tả, schema (các cột/trường), nơi lưu trữ, người sở hữu, lần cập nhật cuối, và mức độ nhạy cảm.

### 1.4.2. Data Governance

Data governance là bộ quy tắc và quy trình đảm bảo dữ liệu được sử dụng đúng cách, đúng người, đúng mục đích. Bao gồm: xác định ownership, phân loại sensitivity, đặt access policy, và theo dõi compliance.

### 1.4.3. “Sẵn sàng AI” (AI-Readiness)

“Sẵn sàng AI” là khái niệm phân biệt đề 153 với một data catalog truyền thống. Dữ liệu đạt trạng thái “sẵn sàng AI” khi một team AI có thể lấy ra và đưa vào pipeline ngay mà không mất thêm thời gian dọn dẹp, tìm kiếm, hay xin quyền. AI-readiness được đánh giá qua 5 tầng:

| Tầng | Tên | Mô tả |
| --- | --- | --- |
| 1 | Findable | Mọi dataset được đăng ký, mô tả, và tìm kiếm được trong catalog |
| 2 | Understandable | Metadata ngữ nghĩa đầy đủ: mô tả từng cột, kiểu dữ liệu, đơn vị đo, giá trị hợp lệ |
| 3 | Accessible | Access policy rõ ràng, có cơ chế cấp quyền programmatic (API) |
| 4 | Trustworthy | Data lineage đầy đủ, truy vết được nguồn gốc và quá trình biến đổi |
| 5 | Safe | Gắn nhãn AI-usable / restricted để đảm bảo an toàn khi đưa vào model training |

## 1.5. Tech stack định hướng

Theo đề bài, các công nghệ gợi ý bao gồm:

- Data catalog tools (Apache Atlas, Amundsen, DataHub)
- LLM metadata generation (OpenAI / Anthropic API)
- Data lineage tracking
- Sensitivity classification ML

Team được tự chọn công nghệ và cách tiếp cận. Sáng tạo vượt ngoài gợi ý được đánh giá cao.

# 2. Product Canvas

Dưới đây là phân tích chi tiết đề tài AI20K-153 theo framework Product Canvas 8 metrics, giúp định hướng tư duy sản phẩm và lên kế hoạch phát triển MVP.

### [1] Target User

Data team, IT admin & ban lãnh đạo công ty e-commerce
- Primary: Data engineer / Data steward — người trực tiếp quản lý và catalog dữ liệu hàng ngày
- Secondary: IT Admin / CIO — người đặt governance policy, phân quyền truy cập
- Tertiary: Business Analyst / Marketing — người cần tìm và sử dụng dataset cho phân tích, ra quyết định
- Stakeholder: Ban lãnh đạo — cần dashboard tổng quan về data assets và compliance

### [2] Job-to-be-done

Tìm, hiểu và quản trị toàn bộ data assets của công ty
- Tìm nhanh dataset cần dùng mà không phải hỏi khắp nơi
- Biết ai sở hữu, ai được quyền truy cập mỗi dataset
- Hiểu data lineage: dữ liệu đến từ đâu, đã qua xử lý gì
- Phân loại sensitivity level để tuân thủ PDPA / PCI-DSS / quy định nội bộ
- Enforce governance policies tự động thay vì kiểm tra thủ công

### [3] Pain Point

Dữ liệu nằm rải rác, không ai biết cái gì ở đâu
- Fragmented: Data nằm rải rác ở nhiều hệ thống (OMS, PIM, HR, Finance, CRM, Inventory) — không có single source of truth
- Invisible: Không biết công ty có bao nhiêu datasets, format gì, cập nhật lần cuối khi nào
- No ownership: Khi cần data, không biết hỏi ai — không có data owner rõ ràng
- Compliance risk: Dữ liệu khách hàng nhạy cảm có thể bị truy cập sai quyền mà không ai biết
- Duplicate & stale: Nhiều bản copy cùng 1 dataset, không biết bản nào là source of truth

### [4] Current Workaround

Excel, email hỏi đồng nghiệp, wiki nội bộ lỗi thời
- Dùng spreadsheet thủ công để liệt kê datasets — nhanh chóng outdated
- Hỏi qua email/chat nội bộ “ai có data X?” — mất 2–5 ngày mới có câu trả lời
- Wiki/Confluence ghi chú nhưng không ai cập nhật thường xuyên
- IT admin phân quyền bằng tay trên từng hệ thống riêng lẻ
- Sensitivity classification hầu như không có — mọi thứ được treat như “internal” by default

### [5] Problem Statement

Công ty e-commerce có nhiều data assets nhưng thiếu catalog thống nhất và governance tự động
- Công ty e-commerce sở hữu hàng trăm data assets trải dài nhiều bộ phận, nhưng không có hệ thống catalog trung tâm
- Không biết data nào ở đâu, thuộc ai, sensitivity level nào
- Không trace được data lineage — không biết dữ liệu đã qua những bước biến đổi nào
- Governance policies không được enforce nhất quán giữa các hệ thống
- Cần xây dựng AI agent có khả năng tự động catalog, classify, document lineage và enforce policies

### [6] Core Outcome

Mọi data asset được tìm thấy, phân loại & quản trị trong < 1 phút
- Discoverability: Bất kỳ ai cũng tìm được dataset cần dùng trong vòng 60 giây
- Transparency: Mỗi dataset có metadata đầy đủ: owner, description, schema, lineage, sensitivity
- Auto-classification: LLM agent tự phân loại sensitivity đúng ≥ 85%
- Governance: Policies được enforce tự động — alert khi có vi phạm truy cập
- AI-readiness: Data catalog đủ chuẩn để feed vào các AI/ML pipeline khác của công ty

### [7] MVP Features (What to build / What NOT to build)

Agent catalog + classify + lineage viewer — bỏ qua ETL & real-time sync
- BUILD: Web app với auth & phân quyền (admin, data steward, viewer)
- BUILD: LLM agent tự động scan & generate metadata cho data assets
- BUILD: Sensitivity classifier: phân loại mỗi dataset theo 4 level (Public → Restricted)
- BUILD: Data lineage viewer: sơ đồ trực quan hiển thị nguồn gốc & transformations
- BUILD: Search & filter catalog: tìm dataset theo tên (keyword match), lọc theo owner, sensitivity level; tag dùng controlled vocabulary có sẵn (không cho free-text)
- BUILD: Governance dashboard: compliance score, policy violations, alerts
- BUILD: REST API nội bộ (internal) để query catalog, có xác thực bằng API key, document bằng OpenAPI/Swagger. Scope MVP: read-only endpoints (list, search, get detail)
- SKIP: ETL pipeline thực sự (chỉ catalog, không di chuyển data)
- SKIP: Real-time data sync giữa các hệ thống
- SKIP: Full data quality engine (chỉ report, không auto-fix)
- SKIP: Complex RBAC system (giữ đơn giản 3–4 role)
- SKIP: Integration sâu với từng hệ thống legacy (dùng manual import/CSV cho MVP)

### [8] Validation Metric

Coverage, accuracy phân loại, thời gian tìm data & adoption rate
- Catalog coverage: ≥ 80% data assets của 3 hệ thống chính (OMS, CRM, Inventory) được catalog đầy đủ metadata (tên, mô tả, owner, sensitivity, schema)
- Classification accuracy: LLM agent phân loại sensitivity đúng ≥ 85% (trên test set có label)
- Search-to-find time: Người dùng tìm được dataset cần trong < 60 giây (user testing)
- Lineage completeness: ≥ 50% datasets đã catalog có lineage ở mức source-to-destination (hệ thống nguồn → dataset đích); lineage chi tiết (từng bước transformation) là nice-to-have
- Policy violation detection: Phát hiện ≥ 90% vi phạm truy cập trong test scenarios

# 3. Yêu cầu sản phẩm

## 3.1. Yêu cầu tối thiểu (bắt buộc)

Theo quy định của chương trình, sản phẩm phải đáp ứng các điều kiện sau:

- Sản phẩm web/app hoàn chỉnh — deployed online (có URL truy cập)
- Đăng nhập & phân quyền cơ bản
- Giao diện UI/UX hoàn chỉnh
- Quản lý user

## 3.2. Không chấp nhận

- Demo notebook (Jupyter, Colab)
- Script CLI chạy command line
- Prototype chỉ chạy localhost

## 3.3. Khuyến khích

- Mở rộng scope, bổ sung bài toán phụ (ưu tiên: semantic search bằng vector embedding để nâng cao khả năng tìm kiếm catalog; nếu đủ thời gian: chatbot hỏi đáp metadata)
- Phát triển sáng tạo ngoài gợi ý của đề bài
- Tự chọn công nghệ và cách tiếp cận — miễn giải quyết đúng vấn đề cốt lõi

Tài liệu này được tạo tự động dựa trên phân tích đề tài AI20K-153 từ Ngân hàng đề AI Agent Builder Training Program.
