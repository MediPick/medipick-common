# MediPick System Architecture

MediPick is a microservice platform engineered to provide safe, audited, on-demand pharmacy dispensing across Sri Lanka in strict compliance with the **National Medicines Regulatory Authority (NMRA) Act No. 5 of 2015** and **Sri Lanka Medical Council (SLMC)** clinical custody rules.

---

## 1. System Context & Component Diagram

```mermaid
graph TD
    subgraph Client & Portal Layer
        CUI["medipick-customer-ui<br/>(React Native / Expo Mobile)"]
        PUI["medipick-pharmacy-ui<br/>(Next.js Web Dashboard / Port 3001)"]
        ADMIN["MediPick Admin & Compliance Portal<br/>(Super Admin & NMRA Auditors)"]
    end

    subgraph Shared Common Layer [medipick-common]
        BACKEND_CORE["backend/ (medipick_core)<br/>DB Models, Alembic, RBAC, Storage"]
        FRONTEND_UI["frontend/ (@medipick/ui)<br/>Tokens, DataTable, Badges, Modals, Exports"]
        CONTRACTS["contracts/<br/>OpenAPI Specifications & TypeScript Types"]
        DOCS["docs/<br/>Architecture, RBAC, Security/STRIDE, Metrics"]
    end

    subgraph Backend Microservices
        CB["medipick-customer-backend<br/>(FastAPI / Port 8000)"]
        PB["medipick-pharmacy-backend<br/>(FastAPI / Port 8002)"]
        VS["medipick-vision-service<br/>(YOLOv8 AI / Port 8001)"]
    end

    subgraph Infrastructure [medipick-iac]
        PG[(PostgreSQL 15 RDBMS)]
        MINIO[(MinIO / S3 Encrypted Storage)]
        REDIS[(Redis Cache & Anti-Spam Locks)]
        DOCKER[Docker Compose / Cloud Run]
    end

    %% Client Interactions
    CUI -->|HTTPS / REST API| CB
    PUI -->|HTTPS / Bearer JWT| PB
    ADMIN -->|HTTPS / Admin JWT| PB

    %% Dependencies
    CB -->|pip install| BACKEND_CORE
    PB -->|pip install| BACKEND_CORE
    PUI -->|npm install| FRONTEND_UI
    CUI -->|imports tokens| FRONTEND_UI

    %% Backend Persistence & Compute
    CB --> PG
    PB --> PG
    CB --> MINIO
    PB --> MINIO
    CB --> REDIS
    PB --> REDIS
    CB -->|HTTP validate scan| VS
```

---

## 2. Repository Roster & Responsibilities

1. **`medipick-common`**:
   * **`backend/`**: Unified SQLAlchemy models (39 tables), Alembic migrations, RBAC matrices, Stripe payment helpers, MinIO storage manager.
   * **`frontend/`**: Shared UI design tokens, web dashboard components (DataTables, Badges, Modals, Export), and utility formatters.
   * **`contracts/`**: Centralized OpenAPI schema (`openapi.json`) and TypeScript interfaces (`types.ts`).
   * **`docs/`**: Master engineering documentation:
     * [`SECURITY_AND_STRIDE.md`](./SECURITY_AND_STRIDE.md): System Trust Boundaries, STRIDE threat model, and CVSS mitigations.
     * [`METRICS_AND_CALCULATIONS.md`](./METRICS_AND_CALCULATIONS.md): Operational formulas, statutory 90-day renewal cycle, SLA benchmarking, and analytics comparison math.
     * [`ROLES_AND_RBAC.md`](./ROLES_AND_RBAC.md): The 7 built-in dispensary staff roles, 6 canonical permissions, and SLMC custody rules.
     * [`AUTH_AND_LIFECYCLE.md`](./AUTH_AND_LIFECYCLE.md): JWT bearer lifecycle, SMS OTP verification, and session persistence.
     * [`DESIGN_SYSTEM.md`](./DESIGN_SYSTEM.md): Design tokens, card geometry, and typography standards.
2. **`medipick-customer-backend`**: Customer SMS OTP auth, drug catalog, cart management, prescription uploads, Stripe payment integration.
3. **`medipick-pharmacy-backend`**: Staff auth, multi-branch data isolation, prescription quote acceptance, inventory, SLA analytics, NMRA compliance gates, admin endpoints.
4. **`medipick-vision-service`**: YOLOv8 deep learning service for prescription NMRA seal detection, doctor signature identification, and Laplacian image sharpness scoring.
5. **`medipick-customer-ui`**: Mobile-first customer experience built with Expo and NativeWind.
6. **`medipick-pharmacy-ui`**: Next.js desktop dispensary command center with real-time kanban orders, stats analytics, compliance renewal modal, and staff roster.
7. **`medipick-iac`**: Infrastructure as Code: Docker Compose, Terraform GCP Cloud Run, and networking.
8. **`medipick-qa`**: Playwright BDD end-to-end test suite testing the full lifecycle across Customer, Vision, Pharmacy, and Counter pickup.

---

## 3. Trust Boundaries & Security Overview

For full threat analysis, CVSS impact scores, architectural countermeasures, and test verification methods, refer to [`SECURITY_AND_STRIDE.md`](./SECURITY_AND_STRIDE.md).

```mermaid
flowchart LR
    subgraph TB0 [Boundary 0: Untrusted Public Zone]
        C[Customer Mobile / Web]
        STRIPE[Stripe Payment GW]
    end

    subgraph TB1 [Boundary 1: Ingress & DMZ]
        WAF[Cloudflare WAF / Reverse Proxy]
    end

    subgraph TB2 [Boundary 2: Dispensary Operations]
        PUI[Pharmacy UI Web Dashboard]
        Staff[Dispensary Pharmacists & Staff]
    end

    subgraph TB3 [Boundary 3: Platform Admin & Regulatory]
        Admin[MediPick Compliance Admin & NMRA Auditors]
    end

    subgraph TB4 [Boundary 4: Core Services Compute]
        C_API[Customer Backend :8000]
        P_API[Pharmacy Backend :8002]
        V_API[Vision AI Service :8001]
    end

    subgraph TB5 [Boundary 5: Secure Data Core]
        DB[(PostgreSQL 15)]
        S3[(MinIO Encrypted S3)]
        RC[(Redis Cache & Anti-Spam Locks)]
    end

    C --> WAF
    PH --> WAF
    Staff --> PUI --> WAF
    Admin --> WAF

    WAF --> C_API
    WAF --> P_API

    C_API --> V_API
    C_API --> DB
    C_API --> S3
    C_API --> RC

    P_API --> DB
    P_API --> S3
    P_API --> RC
```

---

## 4. Key Architectural Patterns & Invariants

1. **Strict Multi-Branch Tenant Scoping**:
   * Every request to `medipick-pharmacy-backend` is resolved to a specific `pharmacy_id` derived directly from the authenticated JWT session.
   * Cross-branch data queries or mutations are strictly prohibited at the database query level.
2. **Statutory NMRA Annual License Gate (Section 54)**:
   * Pharmacists operate under annual retail licenses. If a license expires, the branch storefront is immediately blocked (`Storefront Inactive`).
   * Renewal submissions feature an anti-spam single in-flight lock, requiring MediPick Compliance Officer verification before storefront reactivation.
3. **Clinical Custody Verification**:
   * Only staff members with active, verified **SLMC registration numbers** (`Owner / Chief Pharmacist`, `Designated Manager / Pharmacist`, `Staff Pharmacist`) hold permission to review prescriptions and send price quotes (`canReviewRx`, `canApproveQuotes`).
4. **Physical Pickup PIN Custody**:
   * Releasing prescription orders at the dispensary counter requires validating the customer's secret 6-digit **Pickup PIN**, preventing misdispensing and fraud.
5. **Internal UUID vs. Public Order Reference (`MP-XXXXXXXXXX`)**:
   * All database foreign keys and REST API routes use `orders.id` (UUID v4).
   * Customer-facing order references use `orders.order_number` generated centrally by `medipick_core.utils.order_number.allocate_order_number()` in **`MP-XXXXXXXXXX`** format (`MP-` + 10 cryptographically random Crockford Base32 characters excluding `I, L, O, U`, backed by a `UNIQUE` DB constraint and collision-retry loop), displayed consistently across Customer App, Pharmacy Portal, and future Admin Portal.


---

## 5. `medipick-common` Single-Source-of-Truth Package Layout

`medipick-common` is structured as three clean packages so Backend APIs, Mobile (React Native / Expo), Pharmacy Web (Next.js), and the future Admin Portal never duplicate domain logic, types, or UI primitives:

| Package / Directory | Package Name | Consumers | Contents |
| :--- | :--- | :--- | :--- |
| `backend/` | `medipick_core` (Python 3.11) | `medipick-customer-backend`, `medipick-pharmacy-backend`, `medipick-migrate` | SQLAlchemy 2.0 async models, Alembic migrations (`0001_baseline`–`0005_customer_governance`), `OrderFSM`, `NotificationService`, `ChatService`, `PaymentService`, `realtime.py` (Socket.IO), `pagination.py`, `middleware/` (rate-limit & request-size), RBAC, storage abstraction |
| `shared/` | `@medipick/shared` (Platform-agnostic TS) | `medipick-customer-ui`, `medipick-pharmacy-ui`, future Admin Web | Canonical TypeScript DTO contracts (`contracts/types.ts`), `createPoller` & `POLL_INTERVALS`, `visibility.ts`, Socket.IO chat client (`realtime/chatSocket.ts`), shared API client, Sri Lankan phone/currency/date formatters |
| `frontend/` | `@medipick/ui` (Web React / Next.js) | `medipick-pharmacy-ui`, future Admin Web | `NotificationBellPopover` (with persistent `Notices` tab), shared `ChatThread` & `ConversationList`, `CustomSelect`, design tokens, modals, badges |
| `contracts/` & `scripts/` | OpenAPI Specs | All clients & QA | `openapi.customer.json` (146 paths), `openapi.pharmacy.json` (68 paths), generated via `scripts/generate_openapi.py` |

---

## 6. Database Schema & Alembic Migration Chain

All schema changes run through the single `medipick-migrate` container using `medipick-common/backend/alembic/versions/`:

| Revision | Migration File | Scope |
| :--- | :--- | :--- |
| `0001_baseline` | `0001_baseline.py` | Unified baseline schema (users, customers, pharmacies, staff, licenses, medicines, inventory, orders, quotes, prescriptions, issues, ratings, messages, notifications, payments, audit logs) |
| `0002_notification_branch` | `0002_notification_branch.py` | Multi-branch `pharmacy_id` scoping on notifications |
| `0003_pharmacy_bank_branch_code` | `0003_pharmacy_bank_branch_code.py` | Sri Lankan bank branch code & settlement security hold metadata (`bank_hold_until`, `bank_change_count`, bank proof keys) |
| `0004_medicine_category_image` | `0004_medicine_category_image.py` | Category image support and `demand_signals` table |
| `0005_customer_governance` | `0005_customer_governance_and_support.py` | `customer_support_tickets`, `customer_support_messages`, `pharmacy_support_messages`, `privacy_requests`, `content_reports`, `platform_announcements`; extends `users`, `customers`, `prescriptions`, `order_ratings`, `issues`, `notifications`, `pharmacies`, and `pharmacy_compliance_documents` |

---

## 7. Notification System & Adaptive Visibility-Aware Polling

MediPick intentionally uses **adaptive HTTP polling** (`@medipick/shared/src/polling.ts`) for notifications, order queues, and operational tables (avoiding the operational cost of a dedicated broker/Redis fan-out cluster) while reserving **Socket.IO** for live order chat:

- **Shared `createPoller` Engine**: Automatically pauses timers when the browser tab or mobile app is backgrounded (`visibility.ts` / `appVisibility.ts`), fires an immediate sync on window focus / foreground return, guarantees **no overlapping in-flight requests**, and surfaces an `offline` reconnecting indicator when a poll fails.
- **Canonical `POLL_INTERVALS` (`@medipick/shared/src/polling.ts`)**:
  - Pharmacy Notification Bell: **`5s`** active / **`15s`** idle (idle after **`60s`** without input)
  - Customer Notification Bell: **`15s`**
  - Customer Orders (list/detail): **`5s`** when active order in flight / **`15s`** idle
  - Pharmacy Ready-for-Pickup Board: **`10s`**
  - Chat Inbox Fallback Refresh: **`4s`** (Customer visible page) / **`20s`** (Pharmacy)
- **Notification Persistence & Deep Linking**: Created centrally via `medipick_core/services/notification_service.py` with `target_type` (`ORDER`, `ISSUE`, `SUPPORT_TICKET`, `PRIVACY_REQUEST`, `REVIEW`, `CHAT`, `ACCOUNT`) and `target_id`.
- **Platform Announcements**: Stored in `platform_announcements` (`audience`: `ALL`, `CUSTOMER`, `PHARMACY`) and fetched via `GET /notifications/announcements` on both backends. Displayed as cool-teal cards inside the Customer Notifications feed and as a dismissible header strip + persistent **Notices** tab in the Pharmacy `NotificationBellPopover`.

---

## 8. Real-Time Order Chat Architecture

- **Transport**: Bidirectional **Socket.IO** server mounted in `medipick_core/realtime.py` with shared client helper `@medipick/shared/src/realtime/chatSocket.ts`.
- **Events & History**: Real-time `new_message` and `messages_read` socket events keep both Customer and Pharmacist synchronized with read receipts. REST history (`GET /orders/{orderId}/messages`) returns oldest-first messages capped at `CHAT_HISTORY_MAX = 500`.
- **Attachments**: Photos upload via presigned URLs (`GET /prescriptions/upload-url` / `PUT` blob) with 10 MB size enforcement and render inline in both Customer `PharmacyChatScreen` and Pharmacy `ChatThread` (`@medipick/ui`).
- **Moderation & Safety**: Order-scoped communication only; customers can report individual messages (`CHAT_MESSAGE`) or entire conversations (`CHAT_CONVERSATION`) via `POST /chat/conversations/{orderId}/report`, persisted in `content_reports`.

---

## 9. Customer Governance, Async Support & Demo Seeding (`0005_customer_governance`)

- **Shared Tables Added**: `customer_support_tickets`, `customer_support_messages`, `pharmacy_support_messages`, `privacy_requests`, `content_reports`, and `platform_announcements`.
- **Extended Shared Tables**: `users` (`account_status`, `status_reason`, `deactivated_at`), `customers` (`restriction_reason`), `prescriptions` (`purged_at`), `order_ratings` (`updated_at`), `issues` (`RESOLUTION_PROPOSED`, `CUSTOMER_DECLINED`, `ESCALATED`, customer response & escalation fields, chronological `events`), `notifications` (`target_type`, `target_id`, new `NotificationType` values), `pharmacies` (`deactivated_at`, `deactivation_reason`, `closure_requested_at`), and `pharmacy_compliance_documents` (`license_number`, `expiry_date`).
- **Repeatable Dev/Staging Seed**: `medipick-customer-backend/seed_demo_customer.py` (refuses to run in production; idempotent deterministic UUIDs + `is_demo = true` flag for customer `+94779236973` / Peris and `Healthguard Pharmacy - Nugegoda`).
