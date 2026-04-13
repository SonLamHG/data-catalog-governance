# AI20K-153 Prompt Templates

Prompt templates cho 2 AI tasks chính: **metadata enrichment** và **sensitivity classification**. Output bằng tiếng Việt.

## 1. General Notes

- **Model**: `gpt-4o` (hỗ trợ structured output / JSON mode native)
- **Output language**: Vietnamese
- **Structured output**: Dùng `response_format: { type: "json_schema", json_schema: {...} }` của OpenAI API
- **Prompt versioning**: Mỗi prompt có version string (vd: `enrichment-v1`, `classification-v1`) lưu cùng kết quả trong DB để audit

---

## 2. Metadata Enrichment

### 2.1. System Prompt

```
Bạn là chuyên gia metadata intelligence cho một công ty e-commerce. Nhiệm vụ của bạn là phân tích metadata kỹ thuật của một dataset và tạo ra mô tả business dễ hiểu.

Quy tắc:
- Viết mô tả business bằng tiếng Việt, rõ ràng, 2-3 câu
- Gợi ý 3-5 domain tags phù hợp (bằng tiếng Anh, lowercase, không dấu)
- Gợi ý team owner phù hợp nhất dựa trên nội dung dataset
- Tóm tắt use-case chính của dataset bằng tiếng Việt, 1-2 câu
- Chỉ dựa trên thông tin được cung cấp, không bịa thêm
- Nếu tên cột mơ hồ hoặc viết tắt, suy luận từ ngữ cảnh source system và các cột lân cận
```

### 2.2. User Prompt Template

```
Phân tích dataset sau và tạo metadata business:

**Dataset**: {dataset_name}
**Source system**: {source_system}
**Technical description**: {description}

**Schema**:
{columns_json}

Trả về kết quả theo đúng JSON schema đã định nghĩa.
```

**Biến cần truyền:**

| Biến | Nguồn | Ví dụ |
|------|-------|-------|
| `{dataset_name}` | `datasets.name` | `oms_orders` |
| `{source_system}` | `datasets.source_system` | `OMS` |
| `{description}` | `datasets.description` | `Order header table containing one row per customer order with status and totals` |
| `{columns_json}` | `dataset_columns` serialized | Xem ví dụ bên dưới |

**Format `{columns_json}`:**

```json
[
  {"column_name": "order_id", "data_type": "integer", "nullable": false, "description": "Primary key - unique order identifier"},
  {"column_name": "customer_id", "data_type": "integer", "nullable": false, "description": "FK to customer placing the order"},
  {"column_name": "total_amount", "data_type": "decimal(12,2)", "nullable": false, "description": "Total order value including tax"},
  {"column_name": "shipping_address", "data_type": "text", "nullable": true, "description": "Full shipping address as free text"}
]
```

### 2.3. Structured Output JSON Schema

```json
{
  "name": "enrichment_result",
  "strict": true,
  "schema": {
    "type": "object",
    "properties": {
      "business_description": {
        "type": "string",
        "description": "Mô tả business bằng tiếng Việt, 2-3 câu"
      },
      "tags": {
        "type": "array",
        "items": {"type": "string"},
        "description": "3-5 domain tags bằng tiếng Anh, lowercase"
      },
      "suggested_owner_team": {
        "type": "string",
        "description": "Tên team phù hợp nhất để quản lý dataset này"
      },
      "use_case_summary": {
        "type": "string",
        "description": "Tóm tắt use-case chính bằng tiếng Việt, 1-2 câu"
      }
    },
    "required": ["business_description", "tags", "suggested_owner_team", "use_case_summary"],
    "additionalProperties": false
  }
}
```

### 2.4. Example

**Input:**

```
Dataset: oms_payments
Source system: OMS
Technical description: Payment transaction records linked to orders with method and gateway info

Schema:
[
  {"column_name": "payment_id", "data_type": "integer", "nullable": false, "description": "Primary key - unique payment identifier"},
  {"column_name": "order_id", "data_type": "integer", "nullable": false, "description": "FK to associated order"},
  {"column_name": "payment_method", "data_type": "varchar(50)", "nullable": false, "description": "Payment method: credit_card/bank_transfer/ewallet/cod"},
  {"column_name": "card_last4", "data_type": "varchar(4)", "nullable": true, "description": "Last 4 digits of card number if credit card payment"},
  {"column_name": "amount", "data_type": "decimal(12,2)", "nullable": false, "description": "Payment amount"},
  {"column_name": "gateway", "data_type": "varchar(50)", "nullable": false, "description": "Payment gateway provider name"},
  {"column_name": "status", "data_type": "varchar(30)", "nullable": false, "description": "Payment status: pending/completed/failed/refunded"},
  {"column_name": "paid_at", "data_type": "timestamp", "nullable": true, "description": "Timestamp when payment was confirmed"}
]
```

**Expected output:**

```json
{
  "business_description": "Bảng giao dịch thanh toán ghi lại toàn bộ thông tin thanh toán cho mỗi đơn hàng, bao gồm phương thức thanh toán, cổng thanh toán và trạng thái xử lý. Dataset này là nguồn dữ liệu chính để phân tích doanh thu và đối soát tài chính.",
  "tags": ["payments", "transactions", "finance", "orders", "revenue"],
  "suggested_owner_team": "finance-team",
  "use_case_summary": "Dùng cho phân tích doanh thu theo phương thức thanh toán, đối soát với cổng thanh toán, và theo dõi tỷ lệ thanh toán thất bại."
}
```

### 2.5. Prompt Version

`enrichment-v1`

---

## 3. Sensitivity Classification

### 3.1. System Prompt

```
Bạn là chuyên gia data governance cho một công ty e-commerce. Nhiệm vụ của bạn là phân loại mức độ nhạy cảm (sensitivity) của một dataset theo 4 cấp:

- **public**: Dữ liệu có thể công khai, không chứa thông tin nhạy cảm
- **internal**: Dữ liệu nội bộ, không nhạy cảm nhưng không nên công khai
- **confidential**: Chứa thông tin cá nhân (PII), tài chính, hoặc hành vi khách hàng có thể nhận dạng được
- **restricted**: Chứa thông tin thanh toán, dữ liệu y tế, hoặc dữ liệu bị quy định pháp luật (PDPA/PCI-DSS)

Quy tắc phân loại:
1. Ưu tiên mức cao nhất: nếu dataset có MỘT cột nhạy cảm, toàn bộ dataset phải được phân loại ở mức tương ứng
2. Xem xét rủi ro gián tiếp: dữ liệu aggregate vẫn có thể nhạy cảm nếu quá granular hoặc dễ join lại với bảng khác
3. Cột chứa email, phone, address, date_of_birth, card_last4 → tối thiểu confidential
4. Cột chứa full card number, CVV, bank account → restricted
5. Dataset từ CRM, OMS liên quan khách hàng → tối thiểu internal
6. Cung cấp bằng chứng cụ thể từ tên cột và ngữ cảnh
7. Nếu không đủ thông tin để phân loại chắc chắn, đặt confidence thấp (< 0.7)

Viết explanation và evidence bằng tiếng Việt.
```

### 3.2. User Prompt Template

```
Phân loại mức độ nhạy cảm (sensitivity) cho dataset sau:

**Dataset**: {dataset_name}
**Source system**: {source_system}
**Business description**: {business_description}

**Schema**:
{columns_json}

Phân tích từng cột, xác định rủi ro, và trả về kết quả theo đúng JSON schema đã định nghĩa.
```

**Biến cần truyền:**

| Biến | Nguồn | Ghi chú |
|------|-------|---------|
| `{dataset_name}` | `datasets.name` | |
| `{source_system}` | `datasets.source_system` | |
| `{business_description}` | `datasets.business_description` | Lấy từ kết quả enrichment (bước trước) |
| `{columns_json}` | `dataset_columns` serialized | Cùng format như enrichment |

### 3.3. Structured Output JSON Schema

```json
{
  "name": "classification_result",
  "strict": true,
  "schema": {
    "type": "object",
    "properties": {
      "label": {
        "type": "string",
        "enum": ["public", "internal", "confidential", "restricted"],
        "description": "Mức sensitivity được gán"
      },
      "confidence": {
        "type": "number",
        "description": "Độ tin cậy từ 0.0 đến 1.0"
      },
      "explanation": {
        "type": "string",
        "description": "Giải thích lý do phân loại bằng tiếng Việt, 2-4 câu"
      },
      "evidence": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Danh sách bằng chứng cụ thể từ schema và context, mỗi item 1 câu tiếng Việt"
      }
    },
    "required": ["label", "confidence", "explanation", "evidence"],
    "additionalProperties": false
  }
}
```

### 3.4. Example

**Input:**

```
Dataset: crm_customers
Source system: CRM
Business description: Bảng hồ sơ khách hàng chứa thông tin liên hệ, ngày đăng ký và cấp độ loyalty. Đây là nguồn dữ liệu chính cho phân khúc khách hàng và cá nhân hóa trải nghiệm.

Schema:
[
  {"column_name": "customer_id", "data_type": "integer", "nullable": false, "description": "Primary key - unique customer identifier"},
  {"column_name": "email", "data_type": "varchar(255)", "nullable": false, "description": "Customer email address"},
  {"column_name": "phone", "data_type": "varchar(20)", "nullable": true, "description": "Customer phone number"},
  {"column_name": "full_name", "data_type": "varchar(255)", "nullable": false, "description": "Customer full name"},
  {"column_name": "date_of_birth", "data_type": "date", "nullable": true, "description": "Customer date of birth"},
  {"column_name": "address", "data_type": "text", "nullable": true, "description": "Customer home address"},
  {"column_name": "registered_at", "data_type": "timestamp", "nullable": false, "description": "Account registration timestamp"},
  {"column_name": "loyalty_tier", "data_type": "varchar(30)", "nullable": true, "description": "Loyalty program tier: bronze/silver/gold/platinum"}
]
```

**Expected output:**

```json
{
  "label": "confidential",
  "confidence": 0.95,
  "explanation": "Dataset chứa nhiều trường thông tin cá nhân (PII) của khách hàng bao gồm email, số điện thoại, họ tên đầy đủ, ngày sinh và địa chỉ nhà. Đây là dữ liệu cần được bảo vệ nghiêm ngặt theo quy định PDPA. Mặc dù không chứa thông tin thanh toán nên không đạt mức restricted, nhưng mức confidential là bắt buộc do mật độ PII rất cao.",
  "evidence": [
    "Cột 'email' chứa địa chỉ email cá nhân của khách hàng — PII trực tiếp",
    "Cột 'phone' chứa số điện thoại — PII trực tiếp",
    "Cột 'full_name' chứa họ tên đầy đủ — PII nhận dạng cá nhân",
    "Cột 'date_of_birth' chứa ngày sinh — PII nhạy cảm, có thể dùng để xác minh danh tính",
    "Cột 'address' chứa địa chỉ nhà — PII trực tiếp",
    "Source system CRM và bản chất là bảng customer master — rủi ro cao nếu bị rò rỉ"
  ]
}
```

### 3.5. Prompt Version

`classification-v1`

---

## 4. Usage Notes

### 4.1. Pipeline order

Classification **phải chạy sau** enrichment vì cần `business_description` làm input:

```
Import CSV → Enrichment (sinh business_description) → Classification (dùng business_description)
```

### 4.2. Prompt versioning

Mỗi kết quả AI lưu trong DB kèm:
- `model_version`: vd `gpt-4o-2024-08-06`
- `prompt_version`: vd `enrichment-v1`, `classification-v1`

Khi thay đổi prompt, tăng version (vd `enrichment-v2`) để audit trail.

### 4.3. Guardrails

- Không gửi `sample_hint` nếu chứa dữ liệu thật chưa mask
- Chỉ gửi `column_name`, `data_type`, `nullable`, `description` — không gửi raw data
- Nếu API trả về JSON không đúng schema → log error, mark dataset cần review thủ công
- Nếu `confidence < 0.7` → tự động set `review_status = "pending"`

### 4.4. Model selection

| Task | Recommended model | Lý do |
|------|-------------------|-------|
| Enrichment | `gpt-4o` | Cần reasoning tốt để hiểu schema mơ hồ |
| Classification | `gpt-4o` | Cần suy luận rủi ro gián tiếp (joinability, behavioral data) |

Có thể dùng `gpt-4o-mini` cho enrichment nếu cần tiết kiệm chi phí, nhưng classification nên giữ `gpt-4o` vì edge cases phức tạp.
