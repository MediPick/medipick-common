/**
 * Canonical TypeScript contract for MediPick domain entities.
 * Mirrors the backend models in medipick-common/backend/medipick_core.
 * Used by the customer app, the pharmacy UI and the admin web via @medipick/shared.
 * (medipick-common/contracts/types.ts re-exports this file.)
 */

/** medipick_core.models.user.UserRole */
export type UserRole = 'CUSTOMER' | 'PHARMACIST' | 'PHARMACY_STAFF' | 'PLATFORM_ADMIN';

export type StaffRole =
  | 'Owner / Chief Pharmacist'
  | 'Pharmacy Owner'
  | 'Investor'
  | 'Designated Manager / Pharmacist'
  | 'Staff Pharmacist'
  | 'Dispensary Assistant'
  | 'Dispensary Cashier';

export interface StaffPermissions {
  canReviewRx: boolean;
  canApproveQuotes: boolean;
  canManageInventory: boolean;
  canViewFinancials: boolean;
  canManageStaff: boolean;
  canProcessRefunds: boolean;
}

export interface User {
  id: string;
  phone: string;
  email?: string;
  role: UserRole;
  isActive: boolean;
  createdAt: string;
}

export interface PharmacyStaffProfile {
  id: string;
  userId: string;
  pharmacyId: string;
  staffRole: StaffRole;
  slmcNumber?: string;
  isOwner: boolean;
  isDesignatedManager: boolean;
  onDuty: boolean;
}

export interface Pharmacy {
  id: string;
  name: string;
  registrationNumber: string;
  nmraLicense?: string;
  phone: string;
  email: string;
  address: string;
  city: string;
  latitude: number;
  longitude: number;
  isOpen: boolean;
  deliveryRadiusKm: number;
  status: 'PENDING' | 'VERIFIED' | 'SUSPENDED';
}

/** medipick_core.models.order.OrderState — transitions live in order_fsm.ALLOWED_TRANSITIONS. */
export type OrderState =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'PRESCRIPTION_VALIDATION'
  | 'AWAITING_PRESCRIPTION_UPLOAD'
  | 'REUPLOAD_REQUESTED'
  | 'WAITING_PHARMACY_CONFIRMATION'
  | 'WAITING_CUSTOMER_CONFIRMATION'
  | 'PREPARING'
  | 'READY_FOR_PICKUP'
  | 'COMPLETED'
  | 'CANCELLED'
  | 'CLOSED'
  | 'ISSUE_REPORTED'
  | 'UNDER_REVIEW'
  | 'RESOLVED'
  | 'REJECTED';

/** @deprecated use OrderState */
export type OrderStatus = OrderState;

/** Pay at Counter is the only live method; ONLINE is built but switched off (ONLINE_PAYMENTS_ENABLED). */
export type PaymentMethod = 'PAY_AT_COUNTER' | 'ONLINE';

export type RefundStatus = 'REFUNDED' | 'PARTIAL';

export interface Order {
  id: string;
  orderNumber: string;
  customerId: string;
  pharmacyId: string;
  state: OrderState;
  paymentMethod: PaymentMethod | null;
  isPaid: boolean;
  totalAmount: number;
  refundAmount?: number | null;
  refundStatus?: RefundStatus | null;
  createdAt: string;
  updatedAt: string;
}

export interface Prescription {
  id: string;
  customerId: string;
  fileKey: string;
  fileUrl: string;
  aiClarityScore: number;
  aiSealDetected: boolean;
  pharmacistNotes?: string;
  status: 'PENDING' | 'VERIFIED' | 'REJECTED';
  createdAt: string;
}

export type DispensaryVerificationStatus =
  | 'verified'
  | 'under_review'
  | 'pending_submission'
  | 'rejected'
  | 'expired';

export type ComplianceDocType =
  | 'nmra_license'
  | 'business_registration'
  | 'pharmacist_slmc'
  | 'bank_passbook';

export type ComplianceDocumentStatus = 'verified' | 'under_review' | 'rejected';

export interface ComplianceDocument {
  id: string;
  pharmacyId: string;
  docType: ComplianceDocType;
  title: string;
  fileName: string;
  fileKey?: string;
  fileUrl?: string;
  fileSizeBytes?: number;
  status: ComplianceDocumentStatus;
  expiryDate?: string;
  uploadedAt: string;
  verifiedAt?: string;
}

export type TimePeriod = 'Today' | 'Last 7 Days' | 'This Month' | 'This Year';

export type CompareBenchmark = 'none' | 'prev_period' | 'last_year' | 'target_sla';

export type AdminRole =
  | 'SUPER_ADMIN'
  | 'COMPLIANCE_OFFICER'
  | 'FINANCE_AUDITOR'
  | 'CUSTOMER_SUPPORT_LEAD';

export interface OtpRequestResponse {
  message: string;
  expiresIn: number;
  retryAfterSeconds: number;
  smsSent: boolean;
}

/** medipick_core.schemas.common.PaginationMeta */
export interface PaginationMeta {
  page: number;
  limit: number;
  total: number;
  totalPages: number;
}

/** List endpoints accept limit 1..MAX_PAGE_SIZE; the default equals the cap. */
export const MAX_PAGE_SIZE = 100;

export interface PageQuery {
  page?: number;
  limit?: number;
}

/** Success envelope: { success: true, data, meta? } */
export interface ApiResponse<T> {
  success: true;
  data: T;
  meta?: PaginationMeta;
}

/** Error envelope: { success: false, error: CODE, message, statusCode, fields? } */
export interface ApiErrorBody {
  success: false;
  error: string;
  message: string;
  statusCode: number;
  fields?: Record<string, string>;
}

export type NotificationType =
  | 'ORDER_STATUS_CHANGED'
  | 'QUOTE_RECEIVED'
  | 'PICKUP_READY'
  | 'ORDER_CANCELLED'
  | 'PRESCRIPTION_APPROVED'
  | 'PRESCRIPTION_REJECTED'
  | 'PAYMENT_CONFIRMED'
  | 'PAYMENT_SUCCESSFUL'
  | 'ISSUE_RESOLVED'
  | 'ISSUE_UPDATED'
  | 'CHAT_MESSAGE'
  | 'REVIEW_RECEIVED'
  | 'REVIEW_REPLIED'
  | 'ACCOUNT_ALERT'
  | 'PRIVACY_REQUEST_UPDATE'
  | 'SUPPORT_TICKET_UPDATE'
  | 'PLATFORM_ANNOUNCEMENT'
  | 'SYSTEM'
  | 'NEW_ORDER_RECEIVED'
  | 'QUOTE_ACCEPTED'
  | 'QUOTE_DECLINED'
  | 'PICKUP_EXTENSION_REQUEST'
  | 'LOW_STOCK_ALERT'
  | 'ISSUE_REPORTED'
  | 'PRODUCT_REQUEST_UPDATE'
  | 'COMPLIANCE_ALERT'
  | 'PAYMENT_SETTLEMENT';

export type NotificationCategory =
  | 'orders'
  | 'inventory'
  | 'patients'
  | 'compliance'
  | 'financials'
  | 'system';

export interface NotificationItem {
  id: string;
  type: NotificationType;
  category?: NotificationCategory;
  title: string;
  body: string;
  orderId?: string | null;
  prescriptionId?: string | null;
  targetType?: string | null;
  targetId?: string | null;
  targetTab?: string | null;
  targetSubTab?: string | null;
  read: boolean;
  createdAt: string;
}

export interface NotificationListQuery {
  unreadOnly?: boolean;
  page?: number;
  limit?: number;
}

export interface NotificationUnreadCountResponse {
  unreadCount: number;
}

export interface MarkNotificationReadRequest {
  read: boolean;
}

export interface MarkNotificationReadResponse {
  id: string;
  read: boolean;
}

export interface MarkAllNotificationsReadResponse {
  markedCount: number;
}

export interface PatientCareBadgeCountsDto {
  unreadMessages: number;
  openDisputes: number;
  unansweredReviews: number;
}

export interface InventoryBadgeCountsDto {
  lowStockItems: number;
  actionRequiredRequests: number;
}

export interface ComplianceBadgeCountsDto {
  rejectedDocuments: number;
}

export interface SupportBadgeCountsDto {
  openTickets: number;
}

export interface DashboardNavigationBadgesDto {
  patientCare: PatientCareBadgeCountsDto;
  inventory: InventoryBadgeCountsDto;
  compliance: ComplianceBadgeCountsDto;
  support: SupportBadgeCountsDto;
}

export interface DashboardSummaryDto {
  quotesCount: number;
  urgentOrderCount: number;
  packingCount: number;
  readyCount: number;
  completedCount: number;
  cancelledCount: number;
  totalOrdersToday: number;
  completedToday?: number;
  revenueTodayLKR: number | null;
  pendingRevenueTodayLKR?: number | null;
  pendingActionCount: number;
  activeStaffCount: number;
  lowStockCount: number;
  navigationBadges: DashboardNavigationBadgesDto;
}

export type StatsPeriod = 'today' | '7d' | 'month' | 'year';

export interface PeriodMetricsDto {
  revenue: number;
  orders: number;
  avgBasket: number;
  grossRevenue?: number;
  discountAmount?: number;
  refundAmount?: number;
  counterCashAmount?: number;
  onlinePayoutAmount?: number;
  rxOrdersCount?: number;
  otcOrdersCount?: number;
  mixedOrdersCount?: number;
  attachRate?: number | null;
  quoteAcceptanceRate: number | null;
  avgQuoteTurnaroundMinutes: number | null;
  avgPrepMinutes: number | null;
  onTimeRate: number | null;
}

export interface DrugClassBreakdownDto {
  pomRevenue: number;
  nonRxRevenue: number;
  customRevenue: number;
  pomUnits: number;
  nonRxUnits: number;
  customUnits: number;
  rxWorkflowOrdersCount: number;
  rxWorkflowWithPomCount: number;
}

export interface StatsDto {
  period: StatsPeriod;
  rangeStart: string;
  rangeEnd: string;
  current: PeriodMetricsDto;
  previousPeriod: PeriodMetricsDto;
  lastYear: PeriodMetricsDto;
  targets: Record<string, number>;
  payoutAmount: number;
  payoutDate: string;
  categories: { name: string; percent: number; amount: number }[];
  prevCategories?: { name: string; percent: number; amount: number }[];
  lastYearCategories?: { name: string; percent: number; amount: number }[];
  points: {
    label: string;
    fullLabel: string;
    value: number;
    prevValue?: number;
    lastYearValue?: number;
    rxValue?: number;
    otcValue?: number;
    mixedOrdersCount?: number;
    ordersCount?: number;
  }[];
  rxRevenue: number;
  otcRevenue: number;
  drugClassBreakdown?: DrugClassBreakdownDto;
  prevDrugClassBreakdown?: DrugClassBreakdownDto;
  lastYearDrugClassBreakdown?: DrugClassBreakdownDto;
  activePromotionsCount?: number;
  totalRedemptionsCount?: number;
}

// ─── Order chat (REST on the customer backend; live over Socket.IO) ─────────

/** medipick_core.models.chat.SenderRole */
export type SenderRole = 'CUSTOMER' | 'PHARMACIST' | 'PHARMACY_STAFF' | 'PLATFORM_ADMIN' | 'SYSTEM';

/** medipick_core.schemas.chat.ChatMessageOut — also the `new_message` socket payload. */
export interface ChatMessage {
  id: string;
  orderId: string;
  senderRole: SenderRole;
  senderName: string;
  text: string;
  attachmentUrl: string | null;
  timestamp: string;
  createdAt: string;
  isRead: boolean;
}

/** medipick_core.schemas.chat.SendMessageBody */
export interface SendMessageBody {
  text: string;
  attachmentUrl?: string | null;
}

/** medipick_core.schemas.chat.MarkMessagesReadResponse */
export interface MarkMessagesReadResponse {
  markedCount: number;
}

/** medipick_core.schemas.chat.MessagesReadEvent — the `messages_read` socket payload. */
export interface MessagesReadEvent {
  orderId: string;
  readerRole: string;
  markedCount: number;
}

/** Chat history is capped server-side (CHAT_HISTORY_MAX); the latest messages come back oldest first. */
export const CHAT_HISTORY_MAX = 500;

/** Pharmacy inbox row — medipick-pharmacy-backend ConversationOut (GET /pharmacies/chats). */
export interface ChatConversation {
  id: string;
  orderId: string;
  orderNumber: string;
  patientName: string;
  patientPhoneMasked: string;
  orderType: 'Prescription' | 'OTC Pickup';
  orderStatus: string;
  itemsSummary: string;
  totalLKR: number;
  unreadCount: number;
  lastMessage: string | null;
  lastMessageAt: string | null;
  isOpen: boolean;
  attachmentUrl?: string | null;
  prescriptionUrl?: string | null;
  prescriptionUrls: string[];
}

export type AccountStatus = 'ACTIVE' | 'RESTRICTED' | 'DEACTIVATED' | 'SUSPENDED' | 'DELETED';

export type ExtendedIssueStatus =
  | 'OPEN'
  | 'UNDER_REVIEW'
  | 'RESOLUTION_PROPOSED'
  | 'CUSTOMER_DECLINED'
  | 'ESCALATED'
  | 'RESOLVED'
  | 'REJECTED';

export type CustomerSupportCategory =
  | 'Account and Login'
  | 'Payment and Refund'
  | 'Prescription Upload'
  | 'Order Problems'
  | 'Pharmacy Service'
  | 'Privacy and Data Protection'
  | 'App Technical Problems'
  | 'Other';

export type CustomerSupportStatus =
  | 'OPEN'
  | 'UNDER_REVIEW'
  | 'WAITING_FOR_CUSTOMER'
  | 'RESOLVED'
  | 'CLOSED';

export interface CustomerSupportMessageDto {
  id: string;
  senderRole: 'CUSTOMER' | 'SUPPORT' | 'SYSTEM';
  senderName: string;
  message: string;
  attachmentUrls: string[];
  createdAt: string;
}

export interface CustomerSupportTicketDto {
  id: string;
  ticketNumber: string;
  category: CustomerSupportCategory;
  subject: string;
  description: string;
  orderId: string | null;
  orderNumber: string | null;
  attachmentUrls: string[];
  status: CustomerSupportStatus;
  createdAt: string;
  updatedAt: string;
  messages: CustomerSupportMessageDto[];
}

export type PrivacyRequestType =
  | 'DATA_ANONYMISATION'
  | 'ACCOUNT_DELETION'
  | 'PRESCRIPTION_MEDIA_PURGE'
  | 'PRIVACY_CONCERN'
  | 'PHARMACY_CLOSURE';

export type PrivacyRequestStatus =
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'ACTION_REQUIRED'
  | 'COMPLETED'
  | 'REJECTED';

export interface PrivacyRequestDto {
  id: string;
  requestType: PrivacyRequestType;
  status: PrivacyRequestStatus;
  subject: string | null;
  details: string;
  adminNote: string | null;
  createdAt: string;
  updatedAt: string;
}

export type ReportTargetType =
  | 'CHAT_MESSAGE'
  | 'CHAT_CONVERSATION'
  | 'REVIEW_REPLY'
  | 'CUSTOMER_REVIEW';

export type ContentReportStatus = 'SUBMITTED' | 'UNDER_REVIEW' | 'ACTIONED' | 'DISMISSED';

export interface ContentReportDto {
  id: string;
  targetType: ReportTargetType;
  targetId: string;
  orderId: string | null;
  reason: string;
  explanation: string | null;
  status: ContentReportStatus;
  createdAt: string;
}

export interface PlatformAnnouncementDto {
  id: string;
  audience: 'ALL' | 'CUSTOMER' | 'PHARMACY';
  category: 'MAINTENANCE' | 'SERVICE_INTERRUPTION' | 'POLICY_UPDATE' | 'ANNOUNCEMENT';
  severity: 'INFO' | 'WARNING' | 'CRITICAL';
  title: string;
  body: string;
  startsAt: string;
  endsAt: string | null;
}
