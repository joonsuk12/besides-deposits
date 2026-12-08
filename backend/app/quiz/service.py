"""Service. Spring의 @Service에 해당한다.

오늘의 읽기 퀴즈: 내 관심종목의 실제 공시·지표·리포트로 "읽는 법"을 묻는 문제를 하루 3개 낸다.
- 오늘의 문제(today): 날짜로 정한 난수라서 같은 날에는 같은 문제가 나온다. 유형이 겹치지 않게 3개.
- 더 풀기(extra): 아무 유형·종목에서 새 문제 하나.
- 채점(answer): qid(유형|종목|참조)로 문제를 다시 만들어 정답과 비교한다 (화면이 정답을 미리 알 수 없게).
  답은 마이데이터(my_record, kind=quiz)에 저장한다. 같은 날 같은 문제를 또 내면 처음 결과를 돌려준다.
- 기록(stats): 맞힌 수, 연속 학습일, 유형별 정답률, 최근 틀린 문제(다시 볼 것), 배운 개념 진도표.
- 복습(간격 반복, 2026-12-03): 문제 틀 하나 = 개념 하나. 틀린 개념은 1일 → 3일 → 7일 뒤에 **다른 종목·다른 숫자로**
  다시 낸다. 처음부터 맞힌 개념은 7일 뒤 한 번 더 확인하고, 그것도 맞히면 '익힘'. 오늘의 3문제 중 최대 2개가 복습이고,
  나머지는 아직 안 푼 개념을 먼저 낸다 (같은 개념만 반복되지 않게, 쉬운 개념은 빨리 졸업하게).
"""
import json
import random
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.mydata import repository as mydata_repository
from app.mydata.models import MyRecord
from app.quiz import questions
from app.quiz.bank import CONCEPT_NOTES, CONCEPTS
from app.quiz.questions import TID_TYPE, TYPES, Item
from app.quiz.schemas import (
    AnswerRequest,
    ConceptStat,
    QuizOption,
    QuizQuestion,
    QuizResult,
    StatsResponse,
    TodayResponse,
    TypeStat,
    WrongItem,
)
from app.stock import repository as stock_repository

KIND = "quiz"
DAILY = 3
MAX_REVIEW = 2  # 오늘의 3문제 중 복습 문제는 최대 2개
# 복습 간격: 단계(level)별로 다음 복습까지 며칠. level 3 = 익힘(더 복습 안 함)
NEXT_DAYS = {0: 1, 1: 3, 2: 7}
# 오늘의 문제는 만드는 데 몇 초 걸려서(여러 종목·유형을 시험해 본다) 하루 동안 메모리에 둔다.
# 열쇠에 '어제까지 기록 수'를 넣어, 날이 바뀌거나 기록이 바뀌면 새로 만든다.
_today_cache: dict[tuple, list[tuple[Item, str | None]]] = {}


def _candidates(db: Session) -> list[str]:
    """문제에 쓸 종목: 관심종목(ETF 제외)만. 사용자가 관심 둔 회사로 배워야 기억에 남는다 (2026-11-25 사용자 요청)."""
    watched = [s.code for s in stock_repository.find_watched_stocks(db) if s.market != "ETF"]
    return watched


def _make(db: Session, rng: random.Random, types: list[str], codes: list[str], skip: set[str]) -> Item | None:
    for qtype in types:
        for code in codes:
            try:
                item = questions.build(db, qtype, code, None, rng)
            except Exception as e:  # 한 종목 데이터가 이상해도 다른 문제를 낸다
                db.rollback()
                print(f"  퀴즈 문제 만들기 실패({qtype}, {code}): {e!r}")
                item = None
            if item and item.qid not in skip:
                return item
    return None


def today(db: Session) -> TodayResponse:
    day = date.today()
    rng = random.Random(f"quiz-{day.isoformat()}")
    codes = _candidates(db)
    records = _records(db)
    # 오늘 고를 문제는 '어제까지' 기록으로 정한다 (오늘 답하는 동안 문제가 바뀌지 않게)
    before = [r for r in records if r[1].get("day", "") < day.isoformat()]
    key = (day.isoformat(), len(before), tuple(codes))
    if key not in _today_cache:
        _today_cache.clear()
        _today_cache[key] = _pick_today(db, rng, codes, before, records)
    answered = _answered_today(db)
    out = []
    for i, note in _today_cache[key]:
        q = _to_question(i, answered.get(i.qid))
        if note:
            q.review, q.review_note = True, note
        out.append(q)
    return TodayResponse(day=day, questions=out, done=sum(1 for q in out if q.result))


def _prefer_unused(codes: list[str], items: list[Item], rng: random.Random) -> list[str]:
    """오늘 문제에 아직 안 나온 종목을 앞으로 (세 문제가 한 종목에 몰리지 않게)."""
    used = {i.code for i in items}
    shuffled = codes[:]
    rng.shuffle(shuffled)
    return [c for c in shuffled if c not in used] + [c for c in shuffled if c in used]


def _pick_today(db: Session, rng: random.Random, codes: list[str], before: list, records: list) -> list[tuple[Item, str | None]]:
    day = date.today()
    states = _concept_states(before)
    seen_qids = {c.get("qid") for _, c in records}
    items: list[Item] = []
    reviews: dict[str, str] = {}  # qid → 복습 안내

    # 1) 복습할 개념 (예정일이 지난 것부터, 다른 종목·다른 숫자로)
    due = sorted((st for st in states.values() if st["due"] and st["due"] <= day), key=lambda st: (st["due"], st["level"]))
    for st in due:
        if len(reviews) >= MAX_REVIEW:
            break
        item = _make_concept(db, rng, st["tid"], _prefer_unused(codes, items, rng), {i.qid for i in items} | seen_qids)
        if item:
            items.append(item)
            reviews[item.qid] = _review_note(st)

    # 2) 나머지는 아직 안 푼 개념 → 익히는 중인 개념 → 익힌 개념 순으로
    types = list(TYPES)
    rng.shuffle(types)
    rank = lambda it: 0 if it.tid not in states else (2 if states[it.tid]["level"] >= 3 else 1)  # noqa: E731
    used_types = {i.type for i in items}
    for qtype in types:
        if len(items) >= DAILY:
            break
        if qtype in used_types:
            continue
        used_codes = {i.code for i in items}
        pool = _make_many(db, rng, qtype, _prefer_unused(codes, items, rng), {i.qid for i in items} | seen_qids, 4)
        if pool:
            # 안 푼 개념 먼저, 같으면 오늘 아직 안 나온 종목 먼저
            items.append(min(pool, key=lambda it: (rank(it), it.code in used_codes)))
            used_types.add(qtype)
    if len(items) < DAILY:  # 유형이 모자라면 겹쳐도 채운다
        more = _make(db, rng, types, codes, {i.qid for i in items} | seen_qids)
        if more:
            items.append(more)

    return [(i, reviews.get(i.qid)) for i in items]


def _make_concept(db: Session, rng: random.Random, tid: str, codes: list[str], skip: set[str]) -> Item | None:
    """그 개념의 문제를, 전에 안 푼 종목·데이터로 만든다."""
    qtype = TID_TYPE.get(tid)
    if not qtype:
        return None
    for code in codes:  # 순서는 부르는 쪽이 정한다 (오늘 안 나온 종목 먼저)
        try:
            item = questions.build(db, qtype, code, None, rng, want=tid)
        except Exception as e:
            db.rollback()
            print(f"  복습 문제 만들기 실패({tid}, {code}): {e!r}")
            item = None
        if item and item.qid not in skip:
            return item
    return None


def _make_many(db: Session, rng: random.Random, qtype: str, codes: list[str], skip: set[str], limit: int) -> list[Item]:
    out: list[Item] = []
    for code in codes:
        if len(out) >= limit:
            break
        try:
            item = questions.build(db, qtype, code, None, rng)
        except Exception as e:
            db.rollback()
            print(f"  퀴즈 문제 만들기 실패({qtype}, {code}): {e!r}")
            item = None
        if item and item.qid not in skip:
            out.append(item)
    return out


def _review_note(st: dict) -> str:
    last = st["last_day"].strftime("%m-%d") if st["last_day"] else ""
    if st["level"] == 0:
        return f"{last}에 틀린 개념이에요. 이번엔 다른 종목·다른 숫자로 다시 나와요."
    return f"{last}에 맞힌 개념이에요. 시간이 지나도 기억나는지 확인해요."


def _records(db: Session) -> list[tuple]:
    """퀴즈 기록 (오래된 것부터)."""
    rows = [(r, json.loads(r.context_json or "{}")) for r in mydata_repository.find(db, KIND, None, None)]
    return list(reversed(rows))


def _tid_of(ctx: dict) -> str | None:
    """기록에서 개념 이름. 예전 기록(tid 저장 전)은 qid의 참조값에서 꺼낸다."""
    if ctx.get("tid"):
        return ctx["tid"]
    parts = (ctx.get("qid") or "").split("|")
    if len(parts) != 3:
        return None
    qtype, _, ref = parts
    tid = {"disclosure": ref.split(":")[-1], "valuation": ref, "report": ref.split(":")[-1], "per_change": "per-change"}.get(qtype)
    return tid if tid in CONCEPTS else None


def _concept_states(records: list[tuple]) -> dict[str, dict]:
    """개념별 복습 단계. 틀리면 0단계(내일), 맞히면 한 단계씩(3일 → 7일 → 익힘). 처음부터 맞히면 7일 뒤 한 번만 확인."""
    states: dict[str, dict] = {}
    for _, c in records:
        tid = _tid_of(c)
        if not tid or not c.get("day"):
            continue
        d = date.fromisoformat(c["day"])
        st = states.setdefault(tid, {"tid": tid, "level": -1, "due": None, "attempts": 0, "correct": 0, "last_day": None})
        st["attempts"] += 1
        st["last_day"] = d
        if c.get("correct"):
            st["correct"] += 1
            st["level"] = 2 if st["level"] == -1 else min(st["level"] + 1, 3)
        else:
            st["level"] = 0
        st["due"] = d + timedelta(days=NEXT_DAYS[st["level"]]) if st["level"] < 3 else None
    return states


def extra(db: Session, exclude: list[str]) -> QuizQuestion | None:
    rng = random.Random()
    codes = _candidates(db)
    rng.shuffle(codes)
    types = list(TYPES)
    rng.shuffle(types)
    item = _make(db, rng, types, codes, set(exclude))
    return _to_question(item, None) if item else None


def answer(db: Session, req: AnswerRequest) -> QuizResult:
    item = _rebuild(db, req.qid)
    if item is None:
        raise ValueError("이 문제를 다시 만들 수 없어요 (데이터가 바뀌었을 수 있어요).")
    done = _answered_today(db).get(req.qid)
    if done:  # 오늘 이미 푼 문제면 처음 낸 답의 결과를 돌려준다 (다시 저장하지 않는다)
        return _result(item, done.chosen_key)
    result = _result(item, req.choice)
    chosen_label = dict(item.options).get(req.choice, req.choice)
    mydata_repository.save(
        db,
        MyRecord(
            kind=KIND,
            stock_code=item.code,
            question=item.prompt,
            answer=req.choice,
            answer_label=chosen_label[:60],
            memo="",
            context_json=json.dumps(
                {
                    "qid": item.qid,
                    "type": item.type,
                    "tid": item.tid,
                    "name": item.name,
                    "day": date.today().isoformat(),
                    "correct": result.correct,
                    "correct_key": item.correct,
                    "correct_label": result.correct_label,
                },
                ensure_ascii=False,
            ),
            created_at=datetime.now(),
        ),
    )
    db.commit()
    return result


def stats(db: Session) -> StatsResponse:
    rows = [(r, json.loads(r.context_json or "{}")) for r in mydata_repository.find(db, KIND, None, None)]
    by_type = []
    for key, label in TYPES.items():
        mine = [c for _, c in rows if c.get("type") == key]
        if mine:
            by_type.append(TypeStat(type=key, label=label, total=len(mine), correct=sum(1 for c in mine if c.get("correct"))))
    days = sorted({c.get("day") for _, c in rows if c.get("day")}, reverse=True)
    streak = 0
    expect = date.today()
    if days and days[0] != expect.isoformat():
        expect -= timedelta(days=1)  # 오늘 아직 안 풀었으면 어제까지 이어졌는지 본다
    for d in days:
        if d == expect.isoformat():
            streak += 1
            expect -= timedelta(days=1)
        else:
            break
    wrong = [
        WrongItem(
            created_at=r.created_at,
            type_label=TYPES.get(c.get("type", ""), ""),
            stock_name=c.get("name", ""),
            prompt=r.question,
            correct_label=c.get("correct_label", ""),
        )
        for r, c in rows
        if not c.get("correct")
    ][:5]
    total, correct = len(rows), sum(1 for _, c in rows if c.get("correct"))
    states = _concept_states(list(reversed(rows)))
    order = {"review": 0, "learning": 1, "mastered": 2}
    concepts = sorted(
        (
            ConceptStat(
                tid=st["tid"],
                name=CONCEPTS[st["tid"]],
                type_label=TYPES.get(TID_TYPE.get(st["tid"], ""), ""),
                status="mastered" if st["level"] >= 3 else "review" if st["level"] == 0 else "learning",
                attempts=st["attempts"],
                correct=st["correct"],
                next_due=st["due"],
                explanation=CONCEPT_NOTES.get(st["tid"], ("", ()))[0],
                checks=list(CONCEPT_NOTES.get(st["tid"], ("", ()))[1]),
            )
            for st in states.values()
        ),
        key=lambda c: (order[c.status], c.next_due or date.max),
    )
    due_today = sum(1 for c in concepts if c.next_due and c.next_due <= date.today())
    return StatsResponse(
        total=total,
        correct=correct,
        streak=streak,
        days=len(days),
        by_type=by_type,
        recent_wrong=wrong,
        lines=_lines(total, correct, streak, by_type),
        concepts=concepts,
        total_concepts=len(CONCEPTS),
        mastered=sum(1 for c in concepts if c.status == "mastered"),
        due_today=due_today,
    )


def _lines(total: int, correct: int, streak: int, by_type: list[TypeStat]) -> list[str]:
    if total == 0:
        return []
    out = [f"지금까지 {total}문제 중 {correct}문제를 맞혔어요 ({correct / total * 100:.0f}%)."]
    if streak >= 2:
        out.append(f"{streak}일 연속으로 풀고 있어요.")
    sure = [t for t in by_type if t.total >= 3]
    if sure:
        weak = min(sure, key=lambda t: t.correct / t.total)
        if weak.correct / weak.total < 0.7:
            out.append(f"'{weak.label}' 유형이 아직 어려워요 ({weak.correct}/{weak.total}). 도움말에서 그 부분을 한 번 읽어 보세요.")
    return out


# ── 내부 ──────────────────────────────────────────────


def _rebuild(db: Session, qid: str) -> Item | None:
    parts = qid.split("|")
    if len(parts) != 3:
        return None
    qtype, code, ref = parts
    # 보기 순서는 qid로 정한 난수라 문제를 다시 만들어도 같다
    return questions.build(db, qtype, code, ref or None, random.Random(qid)) if qtype in TYPES else None


def _answered_today(db: Session) -> dict[str, QuizResult]:
    """오늘 푼 문제의 결과 (qid → 결과). 문제를 다시 만들지 않고 저장된 값으로 만든다."""
    out: dict[str, QuizResult] = {}
    today_iso = date.today().isoformat()
    for r in mydata_repository.find(db, KIND, None, None):
        c = json.loads(r.context_json or "{}")
        if c.get("day") != today_iso or c.get("qid") in out:
            continue
        out[c["qid"]] = QuizResult(
            correct=bool(c.get("correct")),
            chosen_key=r.answer,
            correct_key=c.get("correct_key", ""),
            correct_label=c.get("correct_label", ""),
            explanation="",
        )
    return out


def _to_question(item: Item, done: QuizResult | None) -> QuizQuestion:
    q = QuizQuestion(
        qid=item.qid,
        type=item.type,
        type_label=TYPES[item.type],
        stock_code=item.code,
        stock_name=item.name,
        prompt=item.prompt,
        context=item.context,
        options=[QuizOption(key=k, label=lab) for k, lab in item.options],
        concept=CONCEPTS.get(item.tid, ""),
    )
    if done:
        q.result = _result(item, done.chosen_key)  # 해설까지 다시 채운다
    return q


def _result(item: Item, choice: str) -> QuizResult:
    labels = dict(item.options)
    return QuizResult(
        correct=choice == item.correct,
        chosen_key=choice,
        correct_key=item.correct,
        correct_label=labels.get(item.correct, item.correct),
        explanation=item.explanation,
        checks=item.checks,
        note=item.note,
        link=item.link,
    )
