export interface Borrower {
  borrower_id: string;
  name: string;
  contact_identifier: string;
  village: string;
  district: string;
  state: string;
  occupation: string;
  activity_type: string;
  agriculture_activity: string;
  dairy_activity: string;
  operating_period: string;
  declared_activities: string[];
  record_period_start: string;
  record_period_end: string;
  declared_monthly_inflow?: string | null;
  officer_remarks: string;
  case_status: string;
  last_processing_status: string;
  confirmed_by?: string | null;
  confirmed_at?: string | null;
  is_archived: number;
  document_count?: number;
  transaction_count?: number;
  missing_evidence_count?: number;
  duplicate_review_count?: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentRecord {
  document_id: string;
  borrower_id: string;
  original_filename: string;
  file_ext: string;
  file_size_bytes: number;
  document_category: string;
  processing_status: string;
  ocr_engine_used: string;
  ocr_confidence: number | null;
  language_detected: string;
  page_count: number;
  extracted_txn_count?: number;
  uploaded_at: string;
  processed_at?: string | null;
}

export interface ExtractedLine {
  text_id: string;
  document_id: string;
  line_ref: string;
  original_text: string;
  corrected_text?: string | null;
  detected_language: string;
  normalised_english: string;
  confidence: number;
  is_handwritten: number;
  is_corrected: number;
}

export interface CitationRef {
  kb_doc_id?: string;
  doc_code?: string;
  version?: string;
  rule_id?: string;
  heading?: string;
  excerpt?: string;
  citation: string;
}

export interface TransactionRecord {
  transaction_id: string;
  borrower_id: string;
  document_id?: string | null;
  page_number: number;
  source_ref: string;
  original_description: string;
  corrected_description?: string | null;
  normalised_description: string;
  detected_language: string;
  raw_date_text: string;
  txn_date?: string | null;
  month_key?: string | null;
  raw_amount_text: string;
  amount_decimal?: string | null;
  direction: string;
  reference_id: string;
  masked_account_ref: string;
  counterparty: string;
  is_handwritten: number;
  extraction_confidence: number;
  validation_warnings: string[];
  category: string;
  classification_confidence: number;
  classification_explanation: string;
  seasonality_tag?: string | null;
  citations: CitationRef[];
  review_status: string;
  duplicate_state: string;
  is_excluded_from_totals: number;
  history?: Array<Record<string, unknown>>;
}

export interface CashflowTotals {
  total_inflow: string;
  total_outflow: string;
  net_observed_movement: string;
  operating_and_livelihood_inflow: string;
  non_business_inflows: string;
  business_revenue: string;
  agri_livelihood: string;
  family_own_transfer: string;
  subsidy_benefit: string;
  loan_advance: string;
  asset_sale: string;
  expense_total: string;
  unknown_amount: string;
  transaction_count: number;
  excluded_dup_count: number;
}

export interface MonthlyCashflow {
  month_key: string;
  is_missing_month: boolean;
  total_inflow: string;
  total_outflow: string;
  net_observed_movement: string;
  business_revenue: string;
  agri_livelihood: string;
  family_own_transfer: string;
  subsidy_benefit: string;
  loan_advance: string;
  asset_sale: string;
  expense_total: string;
  unknown_amount: string;
  transaction_count: number;
  excluded_dup_count: number;
  contributing_txn_ids: string[];
}

export interface CashflowResponse {
  period_start: string | null;
  period_end: string | null;
  covered_months: string[];
  missing_months: string[];
  coverage_ratio: string;
  totals: CashflowTotals;
  category_breakdown: Array<{
    category: string;
    amount: string;
    transaction_count: number;
    transaction_ids: string[];
  }>;
  monthly: MonthlyCashflow[];
  reconciliation: {
    status: string;
    inflow_minus_outflow: string;
    category_inflow_sum: string;
    total_inflow: string;
    excluded_duplicate_ids: string[];
    undated_transaction_ids: string[];
    calculation_method: string;
    disclaimer: string;
  };
}

export interface DuplicateMatch {
  match_id: string;
  primary_transaction_id: string;
  candidate_transaction_id: string;
  match_state: string;
  match_kind: string;
  similarity_score: number;
  matching_reason: string;
  evidence: Record<string, unknown>;
  officer_decision: string;
  decision_note?: string | null;
  decided_by?: string | null;
  primary_txn?: TransactionRecord;
  candidate_txn?: TransactionRecord;
}

export interface TransferMatch {
  transfer_id: string;
  source_transaction_id: string;
  counter_transaction_id?: string | null;
  transfer_type: string;
  confidence: number;
  reason: string;
  officer_decision: string;
  source_txn?: TransactionRecord;
  counter_txn?: TransactionRecord | null;
}

export interface EvidenceGap {
  gap_id: string;
  borrower_id: string;
  gap_type: string;
  severity: string;
  description: string;
  suggested_clarification: string;
  document_id?: string | null;
  transaction_id?: string | null;
  month_key?: string | null;
  review_status: string;
  officer_remarks?: string | null;
  identified_at: string;
}

export interface OfficerQuestion {
  question_id: string;
  borrower_id: string;
  question_text: string;
  reason_for_asking: string;
  uncertainty_reason: string;
  topic: string;
  priority: string;
  related_transaction_id?: string | null;
  source_document_id?: string | null;
  source_ref: string;
  citations: CitationRef[];
  resolution_status: string;
  responses?: Array<{
    response_id: string;
    response_text: string;
    responded_by: string;
    created_at: string;
  }>;
}

export interface SeasonalPattern {
  pattern_category: string;
  pattern_label: string;
  title: string;
  description: string;
  months: string[];
  total_amount: string;
  transaction_count?: number;
  transaction_ids: string[];
  caveat: string;
}

export interface BusinessProfile {
  enterprise_type: string;
  declared_occupation: string;
  operating_period: string;
  major_receipt_sources: Array<{ source: string; total: string }>;
  recurring_expenses: Array<{ item: string; total: string }>;
  customer_references: Array<{ name: string; transaction_id: string; category?: string }>;
  supplier_references: Array<{ name: string; transaction_id: string }>;
  asset_evidence: Array<{ transaction_id: string; date: string; amount: string; description: string }>;
  seasonal_summary: string;
  document_coverage: {
    total_documents: number;
    covered_months: string[];
    missing_months: string[];
    coverage_ratio: string;
  };
  activity_comparison: Array<{
    activity: string;
    support_status: string;
    evidence_count: number;
    transaction_ids: string[];
  }>;
  narrative_summary: string;
}

export interface AgentRun {
  run_id: string;
  borrower_id: string;
  agent_name: string;
  current_task: string;
  status: string;
  input_count: number;
  output_count: number;
  dependencies: string[];
  review_required: number;
  summary_message: string;
  execution_ms: number;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
}

export interface AuditLog {
  audit_id: string;
  borrower_id?: string | null;
  event_type: string;
  actor: string;
  action_summary: string;
  source_ref: string;
  details: Record<string, unknown>;
  created_at: string;
}

export type NavPage =
  | "overview"
  | "borrowers"
  | "register"
  | "upload"
  | "ocr"
  | "multilingual"
  | "classification"
  | "reconciliation"
  | "cashflow"
  | "seasonality"
  | "profile"
  | "gaps"
  | "queries"
  | "agents"
  | "knowledge"
  | "scenarios"
  | "reports"
  | "audit"
  | "eval"
  | "settings";
