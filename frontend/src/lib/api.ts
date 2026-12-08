// 백엔드(FastAPI)를 부르는 함수 모음. 화면 코드는 여기 있는 함수만 쓴다.

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8100";

export type Stock = {
  code: string;
  name: string;
  market: string; // KOSPI / KOSDAQ / ETF
  is_watched: boolean;
};

export type Price = {
  date: string; // "2026-11-11"
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type WatchlistItem = {
  code: string;
  name: string;
  market: string;
  date: string | null;
  close: number | null;
  change: number | null;
  change_pct: number | null;
};

export type Report = {
  nid: string;
  item_code: string;
  item_name: string;
  broker: string;
  title: string;
  write_date: string;
  url: string;
  opinion: string | null;
  opinion_type: "buy" | "neutral" | "sell" | null;
  goal_price: number | null;
  prev_goal_price: number | null;
  goal_change: "상향" | "하향" | "유지" | "처음" | null;
  close: number | null;
  gap_pct: number | null;
  headline: string | null;
  points: string[];
  risks: string[];
  terms: { term: string; meaning: string }[];
  // Claude가 초보 말투로 다시 쓴 요약 (아직 없으면 null)
  easy: { one_liner: string; story: string; watch_out: string | null } | null;
};

export type ReportFeed = { date: string; total: number; reports: Report[] };

export type News = {
  id: string;
  stock_code: string;
  office: string;
  title: string;
  url: string;
  published_at: string;
  date: string;
  summary: string;
  cluster_size: number;
  related_titles: string[];
  tone: "good" | "bad" | "neutral";
  topics: string[];
};

async function request<T>(path: string, method = "GET"): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { method });
  if (!res.ok) throw new Error(`요청 실패 (${res.status}): ${path}`);
  return res.json();
}

export const fetchStocks = () => request<Stock[]>("/stocks");
export const fetchStock = (code: string) => request<Stock>(`/stocks/${code}`);
export const fetchWatchlist = () => request<WatchlistItem[]>("/stocks/watchlist");
export const fetchPrices = (code: string, days: number) => request<Price[]>(`/stocks/${code}/prices?days=${days}`);
export const addWatch = (code: string) => request<Stock>(`/stocks/${code}/watch`, "PUT");
export const removeWatch = (code: string) => request<Stock>(`/stocks/${code}/watch`, "DELETE");

export const fetchReportFeed = (date?: string) => request<ReportFeed>(`/reports${date ? `?date=${date}` : ""}`);
export const fetchStockReports = (code: string, limit = 10) =>
  request<Report[]>(`/reports/stock/${code}?limit=${limit}`);
export const fetchStockNews = (code: string, days = 90) => request<News[]>(`/news/stock/${code}?days=${days}`);

export type Valuation = {
  available: boolean;
  message: string | null;
  price: number | null;
  price_date: string | null;
  eps: number | null;
  bps: number | null;
  per: number | null;
  pbr: number | null;
  cns_per: number | null;
  industry_name: string | null;
  industry_per: number | null;
  industry_pbr: number | null;
  per_gap_pct: number | null;
  pbr_gap_pct: number | null;
  per_comment: string | null;
  pbr_comment: string | null;
  focus: "per" | "pbr" | "both" | "none" | null;
  focus_title: string | null;
  focus_reason: string | null;
  focus_also: string[];
  focus_caution: string | null;
  peers: { code: string; name: string; per: number | null; pbr: number | null }[];
};

export type YearValuation = {
  label: string; // "2025.12"
  is_estimate: boolean; // 증권사 예상치인지
  per: number | null; // 적자인 해는 null
  pbr: number | null;
  eps: number | null;
  bps: number | null;
  revenue: number | null; // 억원
  operating_profit: number | null; // 억원
  roe: number | null;
  dividend: number | null;
  source: "naver" | "dart"; // dart: 공시 사업보고서로 계산한 근사치
};

export type Overview = {
  available: boolean;
  message: string | null;
  summary: string[];
  industry_name: string | null;
  years: YearValuation[];
  trend_comment: string | null;
};

export type TrendDay = {
  date: string;
  foreign: number;
  organ: number;
  individual: number;
  foreign_ratio: number | null;
};
export type Trend = {
  available: boolean;
  message: string | null;
  items: TrendDay[]; // 날짜 오름차순
  summary: { days: number; foreign: number; organ: number; individual: number }[];
  comment: string | null;
};
export const fetchTrend = (code: string, days = 180) => request<Trend>(`/trend/stock/${code}?days=${days}`);

export type EtfWeight = { name: string; weight: number; code: string | null; quantity?: string | null };
export type Etf = {
  available: boolean;
  message: string | null;
  name: string | null;
  base_index: string | null;
  issuer: string | null;
  listed_date: string | null;
  summary: string | null;
  total_fee: number | null;
  deviation_rate: number | null;
  tracking_error: number | null;
  total_nav: string | null;
  returns: { label: string; value: number | string | null }[];
  holdings: EtfWeight[];
  holdings_weight_known: boolean;
  holdings_source: string | null;
  assets: EtfWeight[];
  sectors: EtfWeight[];
  dividend_yield: number | null;
  dividend_months: string | null;
  inflows: { label: string; value: string | null }[];
  notes: string[];
};
export const fetchEtf = (code: string) => request<Etf>(`/etf/${code}`);

export const fetchOverview = (code: string) => request<Overview>(`/valuation/stock/${code}/overview`);
export const fetchValuation = (code: string) => request<Valuation>(`/valuation/stock/${code}`);

// 종목 로고 (NewStocks와 같은 출처). 없는 종목은 회색 원으로 보인다.
export const stockLogoUrl = (code: string) => `https://file.alphasquare.co.kr/media/images/stock_logo/kr/${code}.png`;

// "시작하기": 관심 종목이 있으면 그 종목 차트로, 없으면 삼성전자로 간다.
export async function goToStart() {
  let code = "005930";
  try {
    const list = await fetchWatchlist();
    if (list.length > 0) code = list[list.length - 1].code;
  } catch {
    // 백엔드가 꺼져 있어도 차트 화면으로는 이동한다
  }
  window.location.href = `/${code}`;
}

export type Disclosure = {
  rcept_no: string;
  stock_code: string;
  corp_name: string;
  title: string;
  filer: string;
  date: string;
  url: string;
  category: string;
  level: "warn" | "good" | "key" | "info";
  explain: string;
  why: string | null;
  checks: string[];
  is_correction: boolean;
  by_company: boolean;
};

export type DisclosureList = { available: boolean; message: string | null; items: Disclosure[] };

export const fetchStockDisclosures = (code: string, days = 180) =>
  request<DisclosureList>(`/disclosures/stock/${code}?days=${days}`);

export type RiskEvidence = { date: string | null; text: string; url: string | null };
export type RiskStatus = "ok" | "caution" | "danger";
export type RiskCheck = {
  key: string;
  title: string;
  status: RiskStatus;
  summary: string;
  why: string;
  evidence: RiskEvidence[];
};
export type Risk = {
  available: boolean;
  message: string | null;
  period_days: number;
  checks: RiskCheck[];
  counts: Record<RiskStatus, number>;
};
export const fetchRisk = (code: string) => request<Risk>(`/risk/${code}`);

// 마이데이터: 화면의 질문에 답한 기록 (나중에 가공용)
export type MyRecordInput = {
  kind: string;
  stock_code?: string | null;
  question: string;
  answer: string;
  answer_label: string;
  memo?: string;
  context?: Record<string, unknown>;
};
export type MyRecord = Required<MyRecordInput> & { id: number; created_at: string };
export const fetchMyRecords = (kind: string, stockCode?: string, limit = 5) =>
  request<MyRecord[]>(`/mydata?kind=${kind}${stockCode ? `&stock_code=${stockCode}` : ""}&limit=${limit}`);
export async function saveMyRecord(input: MyRecordInput): Promise<MyRecord> {
  const res = await fetch(`${API_URL}/mydata`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`저장 실패 (${res.status})`);
  return res.json();
}

// 타임머신 연습장: 과거 어느 날까지의 정보만 보고 6개월 뒤를 예상해 본다
export type Option = { key: string; label: string };
export type PracticeFact = { label: string; value: string; tone: string; hint: string | null; key: boolean };
export type PracticeYear = {
  year: number;
  revenue: number | null;
  operating_profit: number | null;
  net_income: number | null;
  revenue_growth: number | null;
  op_margin: number | null;
  roe: number | null;
  per: number | null;
  pbr: number | null;
};
export type SectorGuide = {
  name: string;
  focus: "per" | "pbr" | "both" | "none";
  title: string;
  reason: string;
  also: string[];
  caution: string | null;
};
export type PracticeQuestion = {
  available: boolean;
  message: string | null;
  code: string | null;
  name: string | null;
  market: string | null;
  industry: string | null;
  as_of: string | null;
  horizon_label: string;
  prices: Price[];
  sector: SectorGuide | null;
  market_facts: PracticeFact[];
  price_facts: PracticeFact[];
  value_facts: PracticeFact[];
  growth_facts: PracticeFact[];
  krx_sector: string | null;
  sector_facts: PracticeFact[];
  rate_facts: PracticeFact[];
  years: PracticeYear[];
  guesses: Option[];
  reasons: Option[];
};
export type PracticeAnswer = {
  name: string;
  as_of: string;
  end_date: string;
  guess_label: string;
  outcome: "up" | "flat" | "down";
  outcome_label: string;
  correct: boolean;
  return_pct: number;
  index_name: string;
  index_return_pct: number | null;
  max_up_pct: number;
  max_down_pct: number;
  comment: string;
  prices: Price[];
};
export type PracticeStat = { key: string; label: string; total: number; correct: number };
export type PracticeHistory = {
  total: number;
  correct: number;
  by_guess: PracticeStat[];
  by_reason: PracticeStat[];
  lines: string[];
  items: {
    created_at: string;
    code: string | null;
    name: string;
    as_of: string;
    guess_label: string;
    outcome_label: string;
    correct: boolean;
    return_pct: number;
  }[];
};
export const fetchPracticeQuestion = (code?: string) =>
  request<PracticeQuestion>(`/practice/question${code ? `?code=${code}` : ""}`);
export const fetchPracticeHistory = () => request<PracticeHistory>("/practice/history");
export async function submitPracticeAnswer(input: {
  code: string;
  as_of: string;
  guess: string;
  reasons: string[];
  memo: string;
}): Promise<PracticeAnswer> {
  const res = await fetch(`${API_URL}/practice/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) throw new Error(`제출 실패 (${res.status})`);
  return res.json();
}

// 마이데이터 가공: 위험 신호를 보고 남긴 생각과 그 뒤 주가
export type RiskReactionItem = {
  id: number;
  created_at: string;
  stock_code: string;
  name: string;
  answer: string;
  answer_label: string;
  memo: string;
  flagged: string[];
  close_then: number | null;
  close_then_date: string | null;
  close_now: number | null;
  close_now_date: string | null;
  change_pct: number | null;
  days: number | null;
};
export type MyInsights = {
  lines: string[];
  risk_items: RiskReactionItem[];
  risk_groups: { answer: string; label: string; count: number; avg_change_pct: number | null; counted: number }[];
  total_records: number;
};
export const fetchMyInsights = () => request<MyInsights>("/mydata/insights");
export const MYDATA_EXPORT_URL = `${API_URL}/mydata/export`;

// 오늘의 읽기 퀴즈: 내 관심종목의 실제 공시·지표로 "읽는 법"을 묻는 정답 있는 문제
export type QuizResult = {
  correct: boolean;
  chosen_key: string;
  correct_key: string;
  correct_label: string;
  explanation: string;
  checks: string[];
  note: string | null;
  link: string | null;
};
export type QuizQuestion = {
  qid: string;
  type: string;
  type_label: string;
  stock_code: string;
  stock_name: string;
  prompt: string;
  context: string[];
  options: Option[];
  result: QuizResult | null;
  concept: string;
  review: boolean;
  review_note: string | null;
};
export type QuizToday = { day: string; questions: QuizQuestion[]; done: number };
export type QuizStats = {
  total: number;
  correct: number;
  streak: number;
  days: number;
  by_type: { type: string; label: string; total: number; correct: number }[];
  recent_wrong: { created_at: string; type_label: string; stock_name: string; prompt: string; correct_label: string }[];
  lines: string[];
  concepts: {
    tid: string;
    name: string;
    type_label: string;
    status: "review" | "learning" | "mastered";
    attempts: number;
    correct: number;
    next_due: string | null;
    explanation: string;
    checks: string[];
  }[];
  total_concepts: number;
  mastered: number;
  due_today: number;
};
export const fetchQuizToday = () => request<QuizToday>("/quiz/today");
export const fetchQuizStats = () => request<QuizStats>("/quiz/stats");
export const fetchQuizExtra = (exclude: string[]) =>
  request<QuizQuestion | null>(`/quiz/extra?exclude=${encodeURIComponent(exclude.join(","))}`);
export async function submitQuizAnswer(qid: string, choice: string): Promise<QuizResult> {
  const res = await fetch(`${API_URL}/quiz/answer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ qid, choice }),
  });
  if (!res.ok) throw new Error(`채점 실패 (${res.status})`);
  return res.json();
}
