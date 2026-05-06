# Báo cáo Flow Hoạt động — AI20K Data Catalog & Governance

**Ngày:** 06/05/2026
**Phạm vi:** Mô tả luồng nghiệp vụ chính của hệ thống Data Catalog & Governance
**URL Production:** http://catalog.sonlamhg.io.vn

---

## 1. Đăng nhập

Người dùng truy cập hệ thống qua hai phương thức: tài khoản nội bộ (email/mật khẩu) hoặc SSO Google. Tài khoản demo (`steward@example.com`, `admin@example.com`) được cung cấp sẵn để thử nghiệm.

![Đăng nhập](image/Screenshot%202026-05-06%20155712.png)

---

## 2. Dashboard — Tổng quan

Sau khi đăng nhập, người dùng thấy ngay tình trạng catalog & governance:
- **Chỉ số tổng:** số dataset, readiness trung bình, số dataset thiếu description, số vi phạm đang mở.
- **Phân bố Sensitivity & Readiness:** biểu đồ cột hiển thị mức nhạy cảm và mức độ sẵn sàng của dataset.
- **Theo nguồn hệ thống / Chờ review / Vi phạm gần đây:** điều hướng nhanh tới các hạng mục cần xử lý.

![Dashboard](image/Screenshot%202026-05-06%20155949.png)

---

## 3. Catalog — Khám phá dataset

Danh sách toàn bộ dataset với bộ lọc đa chiều (Nguồn hệ thống, Sensitivity, Readiness, Tags). Mỗi dòng hiển thị Owner, mức Sensitivity, thanh tiến độ Readiness và tags. Người dùng có thể tìm kiếm full-text hoặc click vào dataset để xem chi tiết.

![Catalog](image/Screenshot%202026-05-06%20155939.png)

---

## 4. Chi tiết Dataset

### 4.1. Tab Readiness — Đánh giá mức độ sẵn sàng

Dataset được chấm theo 5 tier (Not Ready → Renewal) dựa trên 3 trụ cột (Pillars): **Intrinsic Data Quality**, **Documentation & Findability**, **Governance & Trust**. Hệ thống có cơ chế **hard-veto** chặn dataset khi phát hiện rủi ro (ví dụ: PII chưa che). Lịch sử chấm và trạng thái review được hiển thị bên phải.

![Readiness](image/Screenshot%202026-05-06%20160008.png)

### 4.2. Tab Sensitivity — Phân loại nhạy cảm bằng AI

AI tự động phân loại mức nhạy cảm (Nội bộ / Tối mật / Hạn chế) kèm **Confidence score** và **Evidence**. Data Steward có thể review, override hoặc yêu cầu phân loại lại.

![Sensitivity](image/Screenshot%202026-05-06%20160041.png)

### 4.3. Tab Lineage — Truy vết nguồn gốc dữ liệu

Đồ thị lineage hiển thị quan hệ `derived/aggregated` giữa các dataset & nguồn hệ thống. Người dùng chuyển giữa view Graph / Impact / List để phân tích tác động khi thay đổi schema.

![Lineage](image/Screenshot%202026-05-06%20160058.png)

---

## 5. Governance — Vi phạm chính sách

Trang **Vi phạm** liệt kê các policy violation (stale_metadata, missing_description, restricted_pending_review…) phân theo mức độ critical/high/medium/low. Mỗi mục có dataset liên quan, mô tả và thời gian phát hiện để Data Steward xử lý.

![Vi phạm](image/Screenshot%202026-05-06%20155926.png)

---

## 6. Import Dataset

Admin/Data Steward upload metadata qua hai file CSV (datasets + columns), giới hạn 10MB/file, UTF-8. Header được mô tả trực tiếp trong UI để giảm sai sót khi chuẩn bị file.

![Import](image/Screenshot%202026-05-06%20155847.png)

---

## 7. Audit Log — Truy vết hành động

Ghi nhận read-only mọi hành động người dùng (transition readiness, override sensitivity…) theo chuẩn **ISO/IEC 5259-3 §5.1**. Có thể lọc theo Action, Entity type, Actor, khoảng thời gian; mỗi dòng cho phép xem payload chi tiết.

![Audit log](image/Screenshot%202026-05-06%20155827.png)

---

## 8. Quản trị Người dùng

Admin quản lý tài khoản: phân vai trò (Admin / Data Steward / Viewer), nguồn đăng nhập (Local / Google), trạng thái hoạt động và lần đăng nhập gần nhất. Hỗ trợ tìm kiếm và sửa trực tiếp.

![Người dùng](image/Screenshot%202026-05-06%20155644.png)

---

## 9. Triển khai (Deploy) & Hạ tầng

Hệ thống được deploy trên **Google Cloud Platform** (Compute Engine), truy cập qua tên miền **http://catalog.sonlamhg.io.vn**.

### 9.1. VM Instance

- **Tên:** `vinai-data-governance-platform`
- **Region:** `asia-southeast1-c`
- **OS:** Ubuntu 22.04 LTS (x86_64)
- **Trạng thái:** Running

![VM Overview](image/Screenshot%202026-05-06%20161245.png)

### 9.2. Cấu hình Máy

- **Machine type:** `n2-standard-4` (4 vCPUs, 16 GB RAM)
- **CPU platform:** Intel Cascade Lake

![Machine Configuration](image/Screenshot%202026-05-06%20161429.png)

### 9.3. Kiến trúc Container (Docker Compose)

Ứng dụng đóng gói thành 4 service chạy bằng Docker, phía trước có Nginx làm reverse proxy:

| Container | Image | Port | Vai trò |
|---|---|---|---|
| `a20-app-024-nginx` | nginx:alpine | 80 | Reverse proxy / entrypoint |
| `a20-app-024-frontend` | a20-app-024-frontend | 3000 | Next.js UI |
| `a20-app-024-backend` | a20-app-024-backend | 8000 | FastAPI API |
| `a20-app-024-db` | postgres:16 | 5432 | Database |

![Docker containers](image/Screenshot%202026-05-06%20161606.png)

---

## Tóm tắt Flow

```
Đăng nhập → Dashboard → Catalog → Dataset Detail
                                     ├─ Readiness (chấm 5-tier)
                                     ├─ Sensitivity (AI + review)
                                     └─ Lineage (truy vết)
                          → Vi phạm (xử lý policy)
                          → Import (nạp metadata CSV)
                          → Audit log (truy vết hành động)
                          → Người dùng (RBAC quản trị)
```

Hệ thống vận hành theo vòng lặp: **Import metadata → AI enrichment & classification → Review/Approve → Monitor vi phạm → Audit**, đảm bảo dữ liệu luôn được kiểm soát theo RBAC và tuân thủ chuẩn ISO/IEC 5259-3.
