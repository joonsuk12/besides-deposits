"""DTO. Spring의 Request/Response DTO에 해당한다."""
import datetime

from pydantic import BaseModel, Field


class QuizOption(BaseModel):
    key: str
    label: str


class QuizResult(BaseModel):
    """답을 낸 뒤 보여줄 정답과 해설."""

    correct: bool
    chosen_key: str
    correct_key: str
    correct_label: str
    explanation: str  # 왜 그게 답인지
    checks: list[str] = []  # 원문·화면에서 더 확인해 볼 것
    note: str | None = None  # 흔한 착각, 참고 (그 뒤 주가 등)
    link: str | None = None  # 공시 원문 등


class QuizQuestion(BaseModel):
    qid: str  # 문제를 다시 만들 수 있는 열쇠 (유형|종목|참조)
    type: str
    type_label: str
    stock_code: str
    stock_name: str
    prompt: str
    context: list[str] = []  # 문제를 풀 때 볼 숫자·사실
    options: list[QuizOption]
    result: QuizResult | None = None  # 오늘 이미 푼 문제면 결과
    concept: str = ""  # 이 문제가 다루는 개념 이름
    review: bool = False  # 복습 문제인지 (전에 푼 개념을 다른 종목·숫자로 다시)
    review_note: str | None = None  # 예: "11-25에 틀린 개념이에요"


class TodayResponse(BaseModel):
    day: datetime.date
    questions: list[QuizQuestion]
    done: int  # 오늘 문제 중 푼 개수


class AnswerRequest(BaseModel):
    qid: str = Field(max_length=120)
    choice: str = Field(max_length=40)


class TypeStat(BaseModel):
    type: str
    label: str
    total: int
    correct: int


class WrongItem(BaseModel):
    created_at: datetime.datetime
    type_label: str
    stock_name: str
    prompt: str
    correct_label: str


class ConceptStat(BaseModel):
    tid: str
    name: str
    type_label: str
    status: str  # review(다시 볼 개념) / learning(익히는 중) / mastered(익힘)
    attempts: int
    correct: int
    next_due: datetime.date | None  # 다음 복습 날 (익힌 개념은 없음)
    explanation: str = ""  # 개념 노트 (눌러서 펼쳐 보는 설명)
    checks: list[str] = []  # 이 개념에서 확인할 것


class StatsResponse(BaseModel):
    total: int
    correct: int
    streak: int  # 며칠 연속으로 풀었나 (오늘 또는 어제까지 이어진 날 수)
    days: int  # 푼 날 수
    by_type: list[TypeStat]
    recent_wrong: list[WrongItem]  # 다시 볼 것 (최근 틀린 문제)
    lines: list[str]  # 한 줄 돌아보기
    concepts: list[ConceptStat] = []  # 배운 개념 진도표 (복습할 것 먼저)
    total_concepts: int = 0  # 문제 은행의 개념 수
    mastered: int = 0
    due_today: int = 0  # 오늘까지 복습할 개념 수
