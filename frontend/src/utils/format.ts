export const CATEGORIES = [
  "BUSINESS_REVENUE",
  "AGRICULTURE_OR_LIVELIHOOD_RECEIPT",
  "FAMILY_OR_OWN_TRANSFER",
  "SUBSIDY_OR_BENEFIT",
  "LOAN_OR_ADVANCE",
  "ASSET_SALE",
  "EXPENSE",
  "UNKNOWN",
] as const;

export const DOC_TYPES = [
  "bank_statement",
  "passbook",
  "cashbook",
  "upi_summary",
  "invoice",
  "agricultural_receipt",
  "dairy_receipt",
  "subsidy_record",
  "loan_record",
  "asset_sale_document",
  "handwritten_note",
  "unknown_document",
] as const;

export function formatINR(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(num);
}

export function shortCategory(cat: string): string {
  const map: Record<string, string> = {
    BUSINESS_REVENUE: "Business Revenue",
    AGRICULTURE_OR_LIVELIHOOD_RECEIPT: "Agri / Livelihood",
    FAMILY_OR_OWN_TRANSFER: "Family / Own Transfer",
    SUBSIDY_OR_BENEFIT: "Subsidy / Benefit",
    LOAN_OR_ADVANCE: "Loan / Advance",
    ASSET_SALE: "Asset Sale",
    EXPENSE: "Expense",
    UNKNOWN: "Unclassified",
  };
  return map[cat] || cat;
}

// Restrained monochrome + muted institutional slate tones (no rainbow colors)
export function categoryColorClass(cat: string): string {
  switch (cat) {
    case "BUSINESS_REVENUE":
    case "AGRICULTURE_OR_LIVELIHOOD_RECEIPT":
      return "bg-[#EEF2F7] text-[#1E3A5F] border border-[#D3DCE8]";
    case "EXPENSE":
      return "bg-[#F8F3F3] text-[#7C3434] border border-[#E6D4D4]";
    case "ASSET_SALE":
    case "UNKNOWN":
      return "bg-[#FAF6EE] text-[#7A5518] border border-[#E8DAC0]";
    default:
      return "bg-[#F3F4F6] text-[#4B5563] border border-[#E1E4E8]";
  }
}

export function statusColorClass(status: string): string {
  const s = (status || "").toUpperCase();
  if (["COMPLETED", "CONFIRMED", "APPROVED", "EXTRACTED", "EXACT", "RESOLVED", "SUPPORTED", "ANSWERED", "ACTIVE", "CONFIRMED_DUPLICATE", "CONFIRMED_TRANSFER"].includes(s)) {
    return "bg-[#F2F7F4] text-[#1E5C3A] border border-[#CBE0D3]";
  }
  if (["NEEDS_REVIEW", "REVIEW_REQUIRED", "PENDING_REVIEW", "PENDING", "PROBABLE_DUPLICATE", "PARTIALLY_SUPPORTED", "MEDIUM", "OPEN", "UNCONFIRMED_REVIEW_REQUIRED", "LOW_QUALITY"].includes(s)) {
    return "bg-[#FAF6EE] text-[#7A5518] border border-[#E8DAC0]";
  }
  if (["FAILED", "UNREADABLE", "HIGH", "UNSUPPORTED", "MISMATCH", "EXACT_DUPLICATE", "SUPERSEDED", "REJECTED_MATCH"].includes(s)) {
    return "bg-[#FAF2F2] text-[#8A2C2C] border border-[#E5C9C9]";
  }
  return "bg-[#F3F4F6] text-[#4B5563] border border-[#E1E4E8]";
}

// Restrained institutional chart palette (slate-blue, steel, sage, warm gray, muted brick)
export function categoryChartColor(cat: string): string {
  const map: Record<string, string> = {
    BUSINESS_REVENUE: "#1E3A5F",
    AGRICULTURE_OR_LIVELIHOOD_RECEIPT: "#3B6488",
    FAMILY_OR_OWN_TRANSFER: "#6E7F91",
    SUBSIDY_OR_BENEFIT: "#8A99A8",
    LOAN_OR_ADVANCE: "#A5B1BE",
    ASSET_SALE: "#9A7B4F",
    EXPENSE: "#8E4B4B",
    UNKNOWN: "#C1C7CE",
  };
  return map[cat] || "#94A3B8";
}
