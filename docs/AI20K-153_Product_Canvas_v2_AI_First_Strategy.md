# AI20K-153 Product Canvas v2: AI-First Strategy

Tài liệu này brainstorm theo hướng `AI-native` để làm nổi bật kiến thức AI trong bài toán `Quản trị dữ liệu và catalog sẵn sàng AI` cho bối cảnh e-commerce. Mục tiêu không phải chỉ thêm vài tính năng LLM vào một web app catalog, mà là thiết kế sản phẩm sao cho AI thực sự trở thành `core differentiator`.

## 1. Tư duy đúng cho bài toán này

Nếu làm theo cách thông thường, team sẽ xây:

- một web app catalog
- một form import metadata
- một classifier đơn giản
- một dashboard policy cơ bản

Cách đó đúng nhưng chưa nổi bật về AI.

Nếu làm theo hướng `AI-first`, sản phẩm nên được định nghĩa lại là:

`Một AI Data Governance Copilot + Metadata Intelligence Platform`

Nó không chỉ lưu metadata, mà còn:

- tự hiểu dataset ở mức semantic
- tự làm giàu metadata
- tự suy luận sensitivity
- tự đánh giá AI-readiness
- tự phát hiện dữ liệu trùng/overlap
- tự gợi ý lineage
- tự giải thích policy risk
- hỗ trợ hỏi đáp ngôn ngữ tự nhiên trên catalog

Điểm khác biệt lớn là:

- catalog chỉ là lớp hiển thị
- AI mới là lớp trí tuệ vận hành bên dưới

## 2. Reframe lại bài toán theo hướng AI

Về bản chất, đây là một bài toán `enterprise metadata intelligence`.

AI có thể giải các phần mà con người làm rất chậm:

- hiểu ý nghĩa của tên bảng và tên cột khó hiểu
- nối metadata rời rạc từ nhiều nguồn khác nhau
- suy ra business meaning từ technical schema
- phát hiện PII hoặc payment-sensitive fields
- phát hiện dataset trùng nghĩa nhưng khác tên
- gợi ý owner/team phù hợp
- hỗ trợ truy vấn catalog bằng ngôn ngữ tự nhiên

Thay vì chỉ nghĩ “AI classify sensitivity”, nên nghĩ thành 5 lớp AI:

1. `AI for understanding`
   - hiểu dataset này là gì

2. `AI for organizing`
   - gắn tag, domain, owner, grouping

3. `AI for governing`
   - suy luận risk, sensitivity, usage restriction

4. `AI for discovering`
   - semantic search, dataset recommendation, QA

5. `AI for operating`
   - review assistant, triage assistant, steward copilot

## 3. Những bài toán AI nên đưa vào để làm sản phẩm nổi bật

## 3.1. Metadata enrichment bằng LLM

Đây là lớp AI bắt buộc vì sát đề bài và dễ tạo demo mạnh.

AI nên sinh ra:

- business description
- use-case summary
- domain tags
- candidate owner/team
- data freshness interpretation
- AI-readiness explanation

Ví dụ:

- schema kỹ thuật: `cust_id`, `ord_ts`, `gross_amt`, `promo_cd`
- AI sinh mô tả business:
  - “Order-level transactional dataset containing customer purchases, pricing and promotional context for revenue analysis and campaign attribution.”

Điều này giúp catalog không còn là danh sách bảng kỹ thuật vô hồn.

## 3.2. Sensitivity classification theo kiểu hybrid reasoning

Đây là chỗ rất hợp để thể hiện kiến thức AI thực chiến.

Không nên làm classifier kiểu:

- `if email in column_name => confidential`

Không nên cũng chỉ làm:

- gửi schema vào LLM rồi lấy đáp án

Cách tốt hơn là `hybrid rules + model reasoning + confidence gating`.

Pipeline nên là:

1. rules engine phát hiện các dấu hiệu cứng
2. model suy luận semantic risk
3. model trả về:
   - predicted label
   - explanation
   - evidence
   - confidence
4. nếu confidence thấp hoặc conflict với rules thì đẩy review

Ví dụ edge cases:

- bảng aggregate doanh thu theo ngày không có PII nhưng joinable với customer segments
- bảng `masked_email_hash` không chứa email raw nhưng vẫn nhạy cảm
- bảng `payment_token_map` không có số thẻ đầy đủ nhưng vẫn rất sensitive
- bảng tên mơ hồ như `tmp_customer_2025_final2`

Đây là nơi team có thể nói rõ rằng mình hiểu `AI safety in enterprise data workflows`.

## 3.3. AI-readiness scoring là core feature

Đây không phải phần bổ sung để “trông AI hơn”, mà là `core feature` của dự án.

Lý do rất rõ:

- đề bài không dừng ở data catalog
- đề bài nhấn mạnh khái niệm `catalog sẵn sàng AI`
- nếu thiếu AI-readiness, sản phẩm sẽ rất dễ trở thành một catalog thông thường có thêm sensitivity classification

Vì vậy, AI-readiness phải được xem là một trụ cột ngang hàng với:

- metadata enrichment
- sensitivity classification
- governance dashboard

### AI-readiness thực sự là gì

AI-readiness không nên được hiểu như một nhãn nhị phân:

- ready
- not ready

Cách đó quá thô và không hỗ trợ ra quyết định.

Thay vào đó, AI-readiness nên là một `multi-dimensional assessment` dựa trên 5 tầng trong đề bài:

- Findable
- Understandable
- Accessible
- Trustworthy
- Safe

Mỗi dataset nên được chấm theo từng tầng, sau đó hệ thống tổng hợp ra:

- `overall readiness score`
- `current readiness level`
- `blocking gaps`
- `recommended next actions`

### AI-readiness phải trả lời được gì

Hệ thống nên giúp người dùng trả lời rõ:

- dataset này hiện đang ở tầng nào
- vì sao chưa lên được tầng tiếp theo
- còn thiếu gì để dùng cho AI/ML pipeline
- dataset này có phù hợp cho:
  - analytics
  - classical ML
  - feature engineering
  - retrieval grounding
  - model training

Nếu làm được điều này, sản phẩm sẽ khác biệt rõ ràng với các catalog CRUD thông thường.

### AI-readiness nên gồm score và explanation

Ví dụ:

- `Overall score: 68/100`
- `Current level: Understandable`
- `Blocked from Accessible because owner and access path are missing`
- `Blocked from Trustworthy because lineage is incomplete`
- `Blocked from Safe because sensitivity review is pending`

Chính phần explanation mới tạo ra giá trị vận hành thực tế.

### AI có vai trò gì trong AI-readiness

AI không nên là người ra quyết định cuối cùng, nhưng AI rất phù hợp để hỗ trợ đánh giá:

- metadata đã đủ nghĩa chưa
- schema có đủ ngữ cảnh cho team AI hiểu không
- business description có rõ ràng không
- dataset có dấu hiệu phù hợp cho use case AI nào
- có rủi ro nào khiến dataset chưa safe cho training hoặc retrieval không

### Cách chấm AI-readiness nên là hybrid

Tốt nhất là kết hợp:

- `rules-based checks`
- `LLM-based assessment`
- `human review override`

Ví dụ cho từng tầng:

`Findable`
- có trong catalog chưa
- có search được chưa
- có tag/domain chưa

`Understandable`
- có business description chưa
- có mô tả schema/field chưa
- có semantic tags hoặc glossary mapping chưa

`Accessible`
- có owner chưa
- có access path hoặc request path chưa
- có API hoặc quy trình cấp quyền chưa

`Trustworthy`
- có lineage chưa
- có source-of-truth rõ chưa
- có timestamp cập nhật và provenance chưa

`Safe`
- có sensitivity label chưa
- có policy mapping chưa
- có trạng thái `AI-usable` hoặc `restricted` chưa

AI nên giúp đánh giá chất lượng và semantic completeness, còn rules giúp enforce điều kiện tối thiểu.

### Output đề xuất cho AI-readiness

```json
{
  "overall_score": 68,
  "current_level": "understandable",
  "dimension_scores": {
    "findable": 92,
    "understandable": 74,
    "accessible": 40,
    "trustworthy": 55,
    "safe": 61
  },
  "blocking_gaps": [
    "No confirmed owner assigned",
    "No API or approved access path",
    "Lineage only available at source-system level",
    "Sensitivity classification not yet human-reviewed"
  ],
  "recommended_actions": [
    "Assign data steward or owner",
    "Add approved access request path",
    "Confirm downstream lineage",
    "Review sensitivity label before AI usage"
  ]
}
```

### Vì sao đây là feature rất hợp để thể hiện AI

Đây là nơi team có thể chứng minh rằng mình không chỉ gọi model API, mà thực sự hiểu:

- metadata intelligence
- governance reasoning
- enterprise AI risk
- data usability for AI systems

AI-readiness là phần kết nối trực tiếp từ `metadata` sang `AI usability`, nên phải được coi là lõi của sản phẩm.

## 3.4. Semantic search bằng embedding

Nếu chỉ có keyword search, sản phẩm sẽ giống công cụ CRUD tốt.

Nếu thêm semantic search đúng cách, hệ thống mới mang tính AI rõ rệt.

Ví dụ user hỏi:

- “dataset nào liên quan đến conversion funnel?”
- “dữ liệu nào có thể dùng để phân tích customer retention?”
- “bảng nào chứa order behavior nhưng không chứa thông tin thanh toán nhạy cảm?”

Keyword search thường không giải tốt.

Semantic search có thể làm bằng:

- embedding cho dataset description
- embedding cho schema summary
- embedding cho tags và glossary terms

Search stack nên là:

1. lexical retrieval
2. vector retrieval
3. re-ranking bằng model

Đây là hướng tốt để trình bày rằng team hiểu `RAG cho metadata systems`, chứ không chỉ RAG cho chatbot tài liệu.

## 3.5. AI Q&A trên catalog

Đây là tính năng rất hợp để “show AI”.

Người dùng có thể hỏi:

- “dataset nào thuộc CRM và dùng được cho churn prediction?”
- “vì sao bảng này bị đánh dấu restricted?”
- “owner của dataset liên quan đến order fulfillment là ai?”
- “những dataset nào có lineage đi từ OMS sang analytics mart?”

Điểm quan trọng:

- chatbot không được trả lời bịa
- mọi câu trả lời phải grounded trên catalog metadata
- phải dẫn nguồn về dataset cards thật

Cách làm nên là:

- retrieve catalog items
- build context window từ metadata đã lưu
- answer with citations to dataset records

Nếu làm tốt, đây là tính năng AI dễ gây ấn tượng nhất khi demo.

## 3.6. AI-assisted lineage inference

Lineage là phần khó vì nhiều tổ chức không có log transformation đầy đủ.

AI có thể giúp suy luận `candidate lineage` từ:

- similarity tên bảng
- overlap cột
- business meaning
- source system naming patterns
- timestamp relationships

Không nên để AI tự ghi lineage cuối cùng mà không review.

Nên làm:

- AI gợi ý lineage
- Data steward approve/reject
- model học từ feedback sau này

Ví dụ:

- `oms_orders_raw` -> `sales_order_daily`
- `crm_customer_profile` -> `customer_ltv_features`

Nếu show được tính năng “AI gợi ý lineage edge” thì sản phẩm sẽ có chiều sâu hơn nhiều.

## 3.7. AI-assisted duplicate / overlap detection

Một pain point thực tế trong data catalog là nhiều bảng na ná nhau.

AI có thể phát hiện:

- dataset trùng nghĩa
- dataset là phiên bản cũ/stale
- dataset gần giống nhau nhưng khác owner
- bảng có thể là derived dataset từ một bảng khác

Đây là ứng dụng rất hay của:

- embeddings
- schema similarity
- metadata graph reasoning

Ví dụ output:

- “Dataset này có 87% tương đồng semantic với `customer_orders_enriched_v1`”
- “Có khả năng đây là stale copy, last update đã cũ hơn 6 tháng”

## 3.8. Steward Copilot cho người quản trị dữ liệu

Đây là hướng AI vận hành rất hợp cho bài toán.

Copilot cho data steward có thể:

- đề xuất metadata còn thiếu
- gợi ý sensitivity override
- tóm tắt các vi phạm policy nổi bật
- ưu tiên review queue
- giải thích vì sao một asset bị đánh cờ đỏ

Thay vì bắt user vào dashboard rồi tự đọc, AI có thể trả lời:

- “3 dataset rủi ro cao nhất hôm nay là gì?”
- “dataset nào cần review trước vì có khả năng chứa customer PII?”
- “policy violation nào ảnh hưởng nhiều asset nhất?”

Đây là cách đưa AI vào `operations workflow`, không chỉ UI trang trí.

## 4. Kiến trúc AI-first đề xuất

## 4.1. AI components nên có

### 1. Metadata Understanding Engine

Chịu trách nhiệm:

- phân tích schema
- tạo business summary
- gắn tag/domain
- gợi ý owner

### 2. Sensitivity Intelligence Engine

Chịu trách nhiệm:

- phát hiện PII / financial / internal-sensitive patterns
- suy luận sensitivity level
- tạo explanation
- tạo confidence

### 3. Lineage Suggestion Engine

Chịu trách nhiệm:

- phát hiện lineage candidates
- scoring lineage confidence
- tạo proposal cho human review

### 4. Semantic Retrieval Engine

Chịu trách nhiệm:

- embedding metadata
- semantic search
- Q&A grounding
- related dataset recommendation

### 5. Governance Reasoning Engine

Chịu trách nhiệm:

- phân tích risk của dataset
- giải thích policy conflict
- gợi ý action cho admin hoặc steward

## 4.2. Dữ liệu đầu vào cho AI nên là gì

AI không nên nhận raw data toàn phần. Nên ưu tiên:

- dataset name
- schema
- column names
- data types
- sample values đã mask/redact
- source system
- owner hints
- existing tags
- lineage context
- policy context

Với sample values, phải có cơ chế:

- masking
- truncation
- opt-in

Vì nhiều dataset có thể chứa thông tin nhạy cảm.

## 4.3. Structured output là bắt buộc

Mọi tác vụ AI nên trả output có schema rõ:

- label
- confidence
- explanation
- evidence
- recommended_action

Không nên dùng text tự do rồi parse thủ công bằng regex.

Ví dụ:

```json
{
  "dataset_summary": "Customer order fact table for completed purchases",
  "domain_tags": ["orders", "commerce", "revenue"],
  "suggested_owner": "commerce-analytics",
  "sensitivity": {
    "label": "confidential",
    "confidence": 0.89,
    "evidence": [
      "contains customer-level order history",
      "can be linked to profile data",
      "includes sensitive pricing behavior"
    ]
  },
  "ai_readiness": {
    "level": "understandable",
    "gaps": [
      "missing lineage confirmation",
      "missing access policy mapping"
    ]
  }
}
```

## 5. AI techniques nên dùng

## 5.1. LLM cho reasoning và metadata generation

Dùng cho:

- mô tả dataset
- Q&A
- sensitivity reasoning
- readiness assessment
- policy explanation

## 5.2. Embeddings cho retrieval và similarity

Dùng cho:

- semantic search
- duplicate detection
- related datasets
- lineage candidate retrieval

## 5.3. Rule engine cho guardrails

Dùng cho:

- detection cứng với PII/payment fields
- chặn auto-approve khi risk cao
- routing sang manual review

## 5.4. Knowledge graph hoặc metadata graph

Đây là phần bổ sung rất đáng cân nhắc nếu muốn làm sâu.

Biểu diễn:

- dataset
- column
- owner
- system
- tag
- policy
- lineage edge

thành graph sẽ giúp:

- query quan hệ
- giải thích lineage tốt hơn
- reasoning policy tốt hơn
- support recommendation engine tốt hơn

Nếu chưa làm graph DB thật, có thể mô phỏng bằng relational DB + graph API logic.

## 5.5. Evaluation framework cho AI

Đây là điểm rất quan trọng nếu muốn thể hiện AI nghiêm túc.

Phải có bộ eval cho:

- sensitivity classification accuracy
- metadata generation quality
- semantic retrieval precision
- grounded QA quality
- false positive / false negative rate cho risk detection

Không có eval thì tính năng AI dễ thành demo cảm tính.

## 6. Những edge cases thực sự đáng nói

Đây là phần rất quan trọng để chứng minh đội hiểu bài toán data thật.

### 6.1. Dataset tên xấu hoặc vô nghĩa

Ví dụ:

- `tmp_01`
- `final_v2_new`
- `abc_order_x`

AI phải suy luận từ schema, source system, và neighboring metadata chứ không thể dựa vào tên bảng.

### 6.2. Mixed sensitivity dataset

Một bảng có thể chứa:

- cột aggregate an toàn
- cột join key nhạy cảm
- cột behavioral signal nhạy cảm gián tiếp

Vì vậy sensitivity nên tính theo:

- column-level evidence
- dataset-level label

### 6.3. Derived table tưởng an toàn nhưng không an toàn

Một bảng đã aggregate nhưng vẫn có thể:

- quá granular
- dễ join lại
- làm lộ hành vi khách hàng

AI reasoning cần hiểu ngữ cảnh này.

### 6.4. Thiếu metadata nhưng vẫn cần ra quyết định

Nhiều trường hợp chỉ có:

- tên bảng
- vài tên cột
- không có owner
- không có sample

Khi đó AI phải:

- trả confidence thấp
- nêu rõ thiếu dữ liệu nào
- đẩy vào review queue

### 6.5. Taxonomy và vocabulary không đồng nhất

Ví dụ:

- `cust_id`, `customer_id`, `cid`
- `gmv`, `gross_sales`, `revenue_amt`

Embedding và glossary mapping rất hữu ích ở đây.

### 6.6. Metadata drift

Schema hoặc business meaning thay đổi theo thời gian.

AI pipeline cần versioned outputs:

- model version
- prompt version
- metadata snapshot version

Nếu không sẽ khó audit.

## 7. Những tính năng AI nên ưu tiên theo thứ tự

Nếu muốn làm sản phẩm nổi bật mà vẫn khả thi, nên ưu tiên:

### Tier 1: Bắt buộc

- AI metadata generation
- sensitivity classification with explanations
- AI-readiness scoring

### Tier 2: Rất nên có nếu tiến độ tốt

- semantic search cho catalog
- AI Q&A grounded trên catalog
- duplicate / similar dataset detection
- lineage suggestion

### Tier 3: Nếu còn thời gian

- steward copilot
- policy remediation suggestions
- feedback learning loop

## 8. Chiến lược demo để làm nổi bật AI

Một demo tốt không nên bắt đầu bằng dashboard.

Nên demo theo flow:

1. import một dataset mới rất “xấu”
   - tên bảng khó hiểu
   - schema chưa có mô tả

2. hệ thống AI tự:
   - tạo mô tả business
   - gắn tag
   - suy luận owner
   - chấm AI-readiness
   - classify sensitivity
   - giải thích lý do

3. user hỏi bằng tự nhiên:
   - “dataset này dùng cho churn prediction được không?”
   - “vì sao nó bị đánh confidential?”

4. hệ thống trả lời có grounding

5. hệ thống gợi ý:
   - dataset tương tự
   - lineage candidate
   - policy risk

Flow này sẽ cho cảm giác đây là `AI platform`, không phải `CRUD app có model API`.

## 9. Rủi ro nếu đi quá AI mà không kiểm soát

Đi theo hướng AI-first rất hấp dẫn, nhưng có 4 rủi ro lớn:

### 1. Hallucination

AI có thể bịa owner, bịa meaning, bịa lineage.

Cách xử lý:

- structured output
- confidence score
- evidence
- human review

### 2. Sensitive data leakage

Prompt có thể vô tình chứa sample values nhạy cảm.

Cách xử lý:

- mask sample data
- chỉ gửi context cần thiết
- log prompt cẩn thận

### 3. Over-automation

Không nên để AI tự quyết định access policy hoặc training eligibility cuối cùng.

Cách xử lý:

- AI đề xuất
- human phê duyệt

### 4. Thiếu evaluation

AI trông “hay” trong demo nhưng fail khi gặp dataset lạ.

Cách xử lý:

- benchmark set
- golden examples
- failure analysis

## 10. Blueprint AI-first thực dụng nhất

Nếu cần chốt một hướng vừa mạnh về AI vừa khả thi, tôi khuyến nghị:

### Core product

- Web app catalog + governance dashboard

### AI layer

- LLM structured metadata enrichment
- hybrid sensitivity classifier
- AI-readiness scorer
- embedding-based semantic search
- grounded catalog Q&A

### Optional stretch goals

- lineage suggestion
- duplicate detection
- steward copilot

## 11. Kết luận

Muốn giải bài toán này theo hướng AI thật sự, cần thay đổi tư duy từ:

- `catalog có tích hợp AI`

thành:

- `AI intelligence platform dùng catalog làm bề mặt thao tác`

Sản phẩm mạnh nhất không phải là sản phẩm có nhiều model nhất, mà là sản phẩm:

- dùng AI đúng chỗ
- có guardrails tốt
- có reasoning giải thích được
- có evaluation rõ ràng
- biến metadata rời rạc thành kiến thức có thể khai thác được

Nếu làm đúng hướng này, project sẽ thể hiện được đồng thời:

- hiểu AI ứng dụng
- hiểu data governance
- hiểu metadata systems
- hiểu edge cases dữ liệu doanh nghiệp
- hiểu cách biến AI thành giá trị sản phẩm chứ không chỉ là tính năng trình diễn

## 12. Phân tích scope trong 6 tuần

Với thời gian thực hiện chỉ `6 tuần`, vấn đề lớn nhất không phải là thiếu ý tưởng, mà là `vỡ scope`. Nếu team cố làm đầy đủ mọi ý tưởng AI trong tài liệu này, khả năng cao sẽ có nhiều demo rời rạc nhưng không có một sản phẩm web hoàn chỉnh, ổn định, deploy được.

Vì vậy cần chia rất rõ:

- phần nào là `core feature` bắt buộc phải giữ
- phần nào là `AI differentiator` nên có nếu còn đủ lực
- phần nào là `stretch feature` chỉ nên làm sau khi core đã ổn

## 12.1. Core feature bắt buộc phải giữ

Đây là những phần gần như không được cắt nếu muốn dự án vừa đúng đề bài, vừa có sản phẩm đủ mạnh để demo.

### 1. Catalog registry

Mỗi dataset phải có hồ sơ tối thiểu:

- tên
- mô tả
- source system
- owner
- schema cơ bản
- sensitivity level
- trạng thái review

Nếu không có lớp registry này, toàn bộ AI layer phía trên sẽ không có nền dữ liệu để hoạt động.

### 2. Search và filter

Người dùng phải tìm được dataset nhanh bằng:

- tên
- owner
- source system
- sensitivity
- tag/domain

Đây là phần core của `discoverability`, là giá trị sản phẩm trực tiếp nhất.

### 3. Auth và role cơ bản

Tối thiểu cần:

- `admin`
- `data_steward`
- `viewer`

Không cần RBAC phức tạp, nhưng bắt buộc phải có kiểm soát truy cập cơ bản vì bài toán liên quan governance.

### 4. AI metadata enrichment

Nếu project muốn thể hiện kiến thức AI rõ ràng, đây là một trong các phần bắt buộc nhất.

AI nên hỗ trợ:

- sinh business description
- gợi ý tag/domain
- gợi ý owner/team

Đây là phần giúp catalog chuyển từ “bảng metadata kỹ thuật” sang “knowledge layer có giá trị thật”.

### 5. Sensitivity classification có explanation

Phải có:

- 4 nhãn `Public / Internal / Confidential / Restricted`
- giải thích ngắn vì sao bị gán nhãn
- confidence hoặc review flag

Đây là phần AI sát với bài toán governance nhất và cũng là điểm chấm dễ thấy nhất.

### 6. AI-readiness scoring

Đây là `core feature`, không phải feature phụ.

Hệ thống phải thể hiện rõ:

- dataset đang ở tầng nào trong 5 tầng AI-readiness
- còn thiếu gì để dùng cho AI/ML
- cần hành động gì để nâng mức readiness

Đây là phần nối trực tiếp từ catalog sang `AI usability`, nên phải được xem là một trụ cột ngang hàng với:

- metadata enrichment
- sensitivity classification
- governance dashboard

### 7. Governance dashboard cơ bản

Tối thiểu nên có:

- tổng số dataset
- phân bố sensitivity
- số dataset thiếu metadata
- số risk flags hoặc policy alerts

Dashboard không cần quá phức tạp, nhưng phải giúp ban giám sát nhìn ra trạng thái catalog.

### 8. Lineage mức cơ bản

Không cần lineage chi tiết từng transformation.

Chỉ cần đủ để thể hiện:

- dataset đến từ hệ thống nào
- dataset nào là nguồn / đích ở mức `source-to-destination`

Điều này đủ bám đề bài mà vẫn khả thi trong 6 tuần.

### 9. Web app deployed online

Đây là yêu cầu cứng của chương trình, nên không được đẩy xuống cuối như một việc phụ.

Core feature chỉ có giá trị khi:

- có URL truy cập
- có auth
- có UI usable

## 12.2. Những phần rất nên có nếu muốn sản phẩm nổi bật hơn nữa về AI

Đây không hẳn là tối thiểu để pass, nhưng gần như nên ưu tiên nếu team muốn project thể hiện rõ tư duy AI-first.

### 1. Semantic search

Nếu chỉ có keyword search, sản phẩm vẫn tốt nhưng chưa thật sự “AI”.

Nếu có semantic search, người dùng có thể tìm theo ý định như:

- “dataset liên quan đến customer retention”
- “dữ liệu nào dùng cho churn prediction”
- “bảng nào có order behavior nhưng không quá nhạy cảm”

Đây là phần rất nên có nếu core đã ổn.

### 2. Review workflow cho output AI

Rất nên có một lớp:

- AI đề xuất
- steward review
- approve hoặc reject

Vì điều này giúp hệ thống:

- enterprise hơn
- an toàn hơn
- giải thích được hơn

và cũng giảm rủi ro hallucination.

## 12.3. Stretch features chỉ nên làm nếu còn thời gian

Các phần dưới đây rất hấp dẫn, nhưng không nên ảnh hưởng tiến độ của core product trong 6 tuần.

### 1. Grounded Q&A / chatbot trên catalog

Đây là feature demo rất mạnh, nhưng chỉ có ý nghĩa khi:

- metadata đã đủ sạch
- retrieval đủ tốt
- grounding đủ chắc

Nếu làm quá sớm, chatbot sẽ dễ thành lớp trả lời đẹp nhưng thiếu tin cậy.

### 2. AI-assisted lineage suggestion

Đây là hướng rất hay về mặt AI, nhưng khó làm đúng nếu metadata nghèo hoặc naming quá lộn xộn.

Nên để phase sau khi:

- catalog đã có dữ liệu tương đối đầy đủ
- team đã hiểu rõ lineage format muốn lưu

### 3. Duplicate / overlap detection

Đây là một bài toán có giá trị thật, nhưng không nên đứng trước:

- search
- enrichment
- classification

Nó phù hợp làm phase tăng chất lượng catalog sau MVP.

### 4. Steward copilot

Ví dụ:

- “3 dataset rủi ro nhất hôm nay là gì?”
- “asset nào nên review trước?”

Rất hay, nhưng vẫn là lớp tối ưu vận hành sau khi core workflow đã chạy ổn.

### 5. Policy remediation suggestion

AI gợi ý cách sửa policy hoặc cách giảm risk là một stretch goal tốt, nhưng không phải thứ nên ưu tiên hơn classification và dashboard.

### 6. Feedback loop / learning from review

Đây là phần rất đúng tư duy AI product, nhưng trong 6 tuần thường chưa đủ dữ liệu review để làm thành hệ thống tốt.

## 12.4. Những gì nên tránh trong 6 tuần

Các phần này rất dễ làm dự án trượt khỏi quỹ đạo:

- ETL pipeline thật
- real-time sync nhiều hệ thống
- complex RBAC
- full data quality engine
- fine-tuning model
- multi-agent orchestration phức tạp
- deep integration với quá nhiều source systems
- graph database nếu chưa có use case thực sự rõ

Những hạng mục này có thể hấp dẫn về mặt kỹ thuật, nhưng không tối ưu cho một timeline ngắn.

## 12.5. Khuyến nghị chốt scope 6 tuần

Nếu cần chốt một scope thực dụng nhất cho 6 tuần, tôi khuyến nghị giữ:

- web app có auth
- catalog dataset registry
- search và filter
- AI metadata enrichment
- sensitivity classification kèm explanation
- AI-readiness scoring
- governance dashboard cơ bản
- lineage mức source-to-destination
- deploy online

Sau khi các phần này ổn định, thứ tự ưu tiên mở rộng nên là:

1. semantic search
2. grounded Q&A trên catalog
3. lineage suggestion
4. duplicate detection
5. steward copilot

## 12.6. Kết luận về scope

Trong 6 tuần, project mạnh nhất không phải project có nhiều tính năng AI nhất, mà là project:

- có core workflow chạy thật
- có AI được đặt đúng vào bài toán
- có explanation và guardrails
- có sản phẩm web hoàn chỉnh, usable, deployed

Nói ngắn gọn:

- `core feature` phải làm cho chắc
- `AI differentiator` phải chọn đúng chỗ
- `stretch feature` chỉ làm khi core đã xong
