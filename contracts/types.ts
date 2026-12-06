/**
 * Canonical TypeScript Interfaces for MediPick Domain Entities
 * Shared across Customer UI and Pharmacy UI
 */

export type UserRole = 'CUSTOMER' | 'PHARMACY_STAFF' | 'PHARMACIST' | 'PHARMACY_ADMIN';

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

export type OrderStatus =
  | 'PENDING'
  | 'QUOTED'
  | 'CONFIRMED'
  | 'PREPARING'
  | 'DISPENSED'
  | 'COMPLETED'
  | 'CANCELLED'
  | 'REJECTED';

export interface Order {
  id: string;
  orderNumber: string;
  customerId: string;
  pharmacyId: string;
  status: OrderStatus;
  totalAmount: number;
  deliveryFee: number;
  isPickup: boolean;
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

export interface ApiResponse<T> {
  success: boolean;
  message?: string;
  data: T;
  meta?: {
    page: number;
    pageSize: number;
    totalItems: number;
    totalPages: number;
  };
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
  points: {
    label: string;
    fullLabel: string;
    value: number;
    rxValue?: number;
    otcValue?: number;
    mixedOrdersCount?: number;
    ordersCount?: number;
  }[];
  rxRevenue: number;
  otcRevenue: number;
  drugClassBreakdown?: DrugClassBreakdownDto;
  activePromotionsCount?: number;
  totalRedemptionsCount?: number;
}
