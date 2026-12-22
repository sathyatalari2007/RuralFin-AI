const BASE = "/api";
const TOKEN_KEY = "ruralfin_session_token";

let unauthorizedHandler: (() => void) | null = null;

export function getAuthToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

export function onUnauthorized(handler: () => void): void {
  unauthorizedHandler = handler;
}

export function authDownloadUrl(path: string): string {
  const token = getAuthToken();
  if (!token) return path;
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}token=${encodeURIComponent(token)}`;
}

async function req<T>(path: string, init?: RequestInit, skipAuthRedirect = false): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...((init?.headers as Record<string, string>) || {}),
  };

  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers,
  });

  if (res.status === 401 && !skipAuthRedirect && unauthorizedHandler) {
    setAuthToken(null);
    unauthorizedHandler();
    throw new Error("Session expired. Please sign in again.");
  }

  if (!res.ok) {
    let msg = res.statusText || `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      const txt = await res.text().catch(() => "");
      if (txt) msg = txt;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Authentication (strictly 8 authorized members)
  login: (member_id: string, password: string) =>
    req<{ access_token: string; token_type: string; expires_at: string; member: any }>(
      "/auth/login",
      { method: "POST", body: JSON.stringify({ member_id, password }) },
      true
    ),
  me: () => req<any>("/auth/me", undefined, true),
  logout: () => req<any>("/auth/logout", { method: "POST" }, true),
  listMembers: () => req<any[]>("/auth/members"),

  health: () => req<any>("/health", undefined, true),
  overview: (borrowerId?: string) =>
    req<any>(borrowerId ? `/overview?borrower_id=${encodeURIComponent(borrowerId)}` : "/overview"),
  listBorrowers: (params?: { search?: string; activity_type?: string; status?: string; include_archived?: boolean }) => {
    const q = new URLSearchParams();
    if (params?.search) q.set("search", params.search);
    if (params?.activity_type) q.set("activity_type", params.activity_type);
    if (params?.status) q.set("status", params.status);
    if (params?.include_archived) q.set("include_archived", "true");
    return req<any[]>(`/borrowers?${q.toString()}`);
  },
  createBorrower: (data: Record<string, unknown>) =>
    req<any>("/borrowers", { method: "POST", body: JSON.stringify(data) }),
  updateBorrower: (id: string, data: Record<string, unknown>) =>
    req<any>(`/borrowers/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  getBorrowerDetail: (id: string) => req<any>(`/borrowers/${id}`),
  confirmBorrower: (id: string, data: { officer_name: string; acknowledge_open_items: boolean; remarks: string }) =>
    req<any>(`/borrowers/${id}/confirm`, { method: "POST", body: JSON.stringify(data) }),

  listDocuments: (borrowerId: string) => req<any[]>(`/borrowers/${borrowerId}/documents`),
  uploadDocuments: (borrowerId: string, files: File[], category: string, autoProcess = true) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("document_category", category);
    fd.append("auto_process", String(autoProcess));
    return req<any>(`/borrowers/${borrowerId}/documents`, { method: "POST", body: fd });
  },
  getDocument: (docId: string) => req<any>(`/documents/${docId}`),
  updateDocCategory: (docId: string, category: string) =>
    req<any>(`/documents/${docId}/category`, { method: "PATCH", body: JSON.stringify({ document_category: category }) }),
  reprocessDoc: (docId: string) => req<any>(`/documents/${docId}/reprocess`, { method: "POST" }),
  setDocStatus: (docId: string, status: string) =>
    req<any>(`/documents/${docId}/status?status=${encodeURIComponent(status)}`, { method: "POST" }),
  correctExtractedText: (textId: string, corrected_text: string) =>
    req<any>(`/extracted-text/${textId}`, { method: "PATCH", body: JSON.stringify({ corrected_text }) }),

  runPipeline: (borrowerId: string, reprocessDocs = false) =>
    req<any>(`/borrowers/${borrowerId}/analyze?reprocess_docs=${reprocessDocs}`, { method: "POST" }),
  getAgents: (borrowerId: string) => req<any>(`/borrowers/${borrowerId}/agents`),

  listTransactions: (borrowerId: string, params?: Record<string, string>) => {
    const q = new URLSearchParams(params || {});
    return req<any[]>(`/borrowers/${borrowerId}/transactions?${q.toString()}`);
  },
  overrideTransaction: (txnId: string, data: Record<string, unknown>) =>
    req<any>(`/transactions/${txnId}/classification`, { method: "PATCH", body: JSON.stringify(data) }),

  getReconciliation: (borrowerId: string) => req<any>(`/borrowers/${borrowerId}/reconciliation`),
  decideDuplicate: (matchId: string, data: { officer_decision: string; decision_note: string; decided_by?: string }) =>
    req<any>(`/duplicates/${matchId}/decide`, { method: "POST", body: JSON.stringify(data) }),
  decideTransfer: (transferId: string, data: { officer_decision: string; decision_note: string; decided_by?: string }) =>
    req<any>(`/transfers/${transferId}/decide`, { method: "POST", body: JSON.stringify(data) }),

  getCashflow: (borrowerId: string, start?: string, end?: string) => {
    const q = new URLSearchParams();
    if (start) q.set("start", start);
    if (end) q.set("end", end);
    return req<any>(`/borrowers/${borrowerId}/cashflow?${q.toString()}`);
  },
  getSeasonality: (borrowerId: string) => req<any>(`/borrowers/${borrowerId}/seasonality`),
  getProfile: (borrowerId: string) => req<any>(`/borrowers/${borrowerId}/profile`),

  listGaps: (borrowerId: string) => req<any[]>(`/borrowers/${borrowerId}/gaps`),
  resolveGap: (gapId: string, data: { review_status: string; officer_remarks: string; resolved_by?: string }) =>
    req<any>(`/gaps/${gapId}`, { method: "PATCH", body: JSON.stringify(data) }),

  listQuestions: (borrowerId: string) => req<any[]>(`/borrowers/${borrowerId}/questions`),
  respondQuestion: (qId: string, data: { response_text: string; responded_by?: string; resolution_status?: string }) =>
    req<any>(`/questions/${qId}/respond`, { method: "POST", body: JSON.stringify(data) }),
  getChatMessages: (borrowerId?: string) =>
    req<any[]>(borrowerId ? `/assistant/messages?borrower_id=${encodeURIComponent(borrowerId)}` : "/assistant/messages"),
  clearChatMessages: (borrowerId?: string) =>
    req<any>(borrowerId ? `/assistant/messages?borrower_id=${encodeURIComponent(borrowerId)}` : "/assistant/messages", { method: "DELETE" }),
  askAssistant: (question: string, borrowerId?: string) =>
    req<any>("/assistant/ask", { method: "POST", body: JSON.stringify({ question, borrower_id: borrowerId || null }) }),

  listScenarios: (borrowerId: string) => req<any[]>(`/borrowers/${borrowerId}/scenarios`),
  createScenario: (borrowerId: string, data: Record<string, unknown>) =>
    req<any>(`/borrowers/${borrowerId}/scenarios`, { method: "POST", body: JSON.stringify(data) }),
  deleteScenario: (scenarioId: string) => req<any>(`/scenarios/${scenarioId}`, { method: "DELETE" }),

  listKnowledge: () => req<any[]>("/knowledge"),
  addKnowledge: (data: Record<string, unknown>) =>
    req<any>("/knowledge", { method: "POST", body: JSON.stringify(data) }),
  searchKnowledge: (query: string, includeSuperseded = false) =>
    req<any[]>("/knowledge/search", { method: "POST", body: JSON.stringify({ query, include_superseded: includeSuperseded }) }),

  listReports: (borrowerId: string) => req<any[]>(`/borrowers/${borrowerId}/reports`),
  generateReport: (borrowerId: string, format: "pdf" | "xlsx" | "csv") =>
    req<any>(`/borrowers/${borrowerId}/reports?format=${format}`, { method: "POST" }),

  listAudit: (borrowerId?: string, eventType?: string) => {
    const q = new URLSearchParams();
    if (borrowerId) q.set("borrower_id", borrowerId);
    if (eventType) q.set("event_type", eventType);
    return req<any[]>(`/audit?${q.toString()}`);
  },
  getLatestEval: () => req<any>("/eval/latest"),
  runEval: () => req<any>("/eval/run", { method: "POST" }),
  getSettings: () => req<any>("/settings"),
};
