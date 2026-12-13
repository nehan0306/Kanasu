import statistics
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assessment import (
    AssessmentCycle,
    AssessmentSession,
    AssessmentSessionQuestion,
)
from app.models.directory import (
    Anganwadi,
    Child,
    OperatorAnganwadiAssignment,
    Teacher,
    TeacherAnganwadiAssignment,
)
from app.models.question_bank import Question, QuestionBankVersion
from app.models.response import AssessmentResponse
from app.schemas.reports import (
    ChildCycleResultDto,
    QuestionOutcomeDto,
    TeacherComponentScoresDto,
    TeacherDataQualityDto,
    TeacherRankingDto,
)
from app.services.assessment_service import AssessmentNotFoundError
from app.services.directory_service import (
    DirectoryAccessDeniedError,
    DirectoryNotFoundError,
    verify_operator_anganwadi_access,
)

PERIOD_DAYS = {
    "monthly": 30,
    "quarterly": 90,
    "yearly": 365,
}


def _period_cutoff(period: str | None) -> tuple[str, datetime | None]:
    normalized = (period or "quarterly").strip().lower()
    if normalized == "all":
        return "all", None
    days = PERIOD_DAYS.get(normalized, PERIOD_DAYS["quarterly"])
    label = normalized if normalized in PERIOD_DAYS else "quarterly"
    return label, datetime.now(timezone.utc) - timedelta(days=days)


def _compute_cycle_result_internal(
    db: Session,
    cycle: AssessmentCycle,
) -> tuple[ChildCycleResultDto, int, int, int]:
    """Compute child cycle result plus (total_questions, missing_count, unclear_count)."""
    child = db.get(Child, cycle.child_id)
    bank = db.get(QuestionBankVersion, cycle.bank_version_id)

    sessions = list(
        db.scalars(
            select(AssessmentSession).where(AssessmentSession.cycle_id == cycle.id)
        ).all()
    )
    stage_order = {"PRE": 0, "POST": 1}
    sessions.sort(key=lambda s: stage_order.get(s.stage, 99))

    outcomes: list[QuestionOutcomeDto] = []
    stage_scores: dict[str, list[float]] = {"PRE": [], "POST": []}

    correct_count = 0
    incorrect_count = 0
    unanswered_count = 0
    unclear_count = 0
    total_questions = 0

    for session in sessions:
        sq_rows = db.execute(
            select(AssessmentSessionQuestion, Question)
            .join(Question, Question.id == AssessmentSessionQuestion.question_id)
            .where(AssessmentSessionQuestion.session_id == session.id)
            .order_by(AssessmentSessionQuestion.sequence_no)
        ).all()
        responses = {
            r.question_id: r
            for r in db.scalars(
                select(AssessmentResponse).where(AssessmentResponse.session_id == session.id)
            ).all()
        }

        for _sq, question in sq_rows:
            total_questions += 1
            resp = responses.get(question.id)
            if resp is None:
                unanswered_count += 1
                outcomes.append(
                    QuestionOutcomeDto(
                        question_id=question.id,
                        prompt_kn=question.prompt_kn,
                        stage=session.stage,
                        capture_status="NO_RESPONSE",
                        evaluation_status="PENDING",
                        transcript_kn=None,
                        score=None,
                    )
                )
                continue

            if resp.capture_status in ("NO_RESPONSE", "SKIPPED_WITH_REASON"):
                unanswered_count += 1
            elif resp.capture_status in ("UNCLEAR", "TECHNICAL_ERROR"):
                unclear_count += 1
            elif resp.evaluation_status == "COMPLETED" and resp.score is not None:
                if resp.score >= 0.5:
                    correct_count += 1
                else:
                    incorrect_count += 1

            if resp.evaluation_status == "COMPLETED" and resp.score is not None:
                stage_scores.setdefault(session.stage, []).append(float(resp.score))

            outcomes.append(
                QuestionOutcomeDto(
                    question_id=question.id,
                    prompt_kn=question.prompt_kn,
                    stage=session.stage,
                    capture_status=resp.capture_status,
                    evaluation_status=resp.evaluation_status,
                    transcript_kn=resp.transcript_kn,
                    score=resp.score,
                )
            )

    pre_score = (
        round((sum(stage_scores["PRE"]) / len(stage_scores["PRE"])) * 100.0, 2)
        if stage_scores["PRE"]
        else None
    )
    post_score = (
        round((sum(stage_scores["POST"]) / len(stage_scores["POST"])) * 100.0, 2)
        if stage_scores["POST"]
        else None
    )
    improvement = (
        round(post_score - pre_score, 2)
        if pre_score is not None and post_score is not None
        else None
    )

    dto = ChildCycleResultDto(
        cycle_id=cycle.id,
        child_id=cycle.child_id,
        child_name=child.display_name if child else None,
        bank_version=bank.version_label if bank else None,
        pre_score=pre_score,
        post_score=post_score,
        improvement=improvement,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unanswered_count=unanswered_count,
        unclear_count=unclear_count,
        outcomes=outcomes,
    )
    return dto, total_questions, unanswered_count, unclear_count


def get_child_cycle_results(
    db: Session,
    operator_id: uuid.UUID,
    cycle_id: uuid.UUID,
) -> ChildCycleResultDto:
    """Retrieve child-level PRE/POST scores and outcomes for a cycle."""
    cycle = db.get(AssessmentCycle, cycle_id)
    if cycle is None:
        raise AssessmentNotFoundError("Assessment cycle not found.")
    verify_operator_anganwadi_access(db, operator_id, cycle.anganwadi_id)
    dto, _, _, _ = _compute_cycle_result_internal(db, cycle)
    return dto


def _build_teacher_report(
    db: Session,
    teacher_id: uuid.UUID,
    anganwadi_id: uuid.UUID,
    cycles: list[AssessmentCycle],
    period_label: str,
) -> TeacherRankingDto:
    settings = get_settings()
    teacher = db.get(Teacher, teacher_id)
    anganwadi = db.get(Anganwadi, anganwadi_id)

    started_count = len(cycles)
    completed_cycles = [c for c in cycles if c.status == "COMPLETED"]

    latest_paired_by_child: dict[uuid.UUID, tuple[datetime, float, float, float]] = {}

    total_questions = 0
    total_missing = 0
    total_unclear = 0

    for cycle in cycles:
        result, q_total, q_missing, q_unclear = _compute_cycle_result_internal(db, cycle)
        total_questions += q_total
        total_missing += q_missing
        total_unclear += q_unclear

        if (
            cycle.status == "COMPLETED"
            and result.pre_score is not None
            and result.post_score is not None
            and result.improvement is not None
        ):
            existing = latest_paired_by_child.get(cycle.child_id)
            if existing is None or cycle.created_at >= existing[0]:
                latest_paired_by_child[cycle.child_id] = (
                    cycle.created_at,
                    result.pre_score,
                    result.post_score,
                    result.improvement,
                )

    pre_scores: list[float] = []
    post_scores: list[float] = []
    improvements: list[float] = []
    improved_count = 0
    unchanged_count = 0
    declined_count = 0
    for _created_at, pre_s, post_s, imp_s in latest_paired_by_child.values():
        pre_scores.append(pre_s)
        post_scores.append(post_s)
        improvements.append(imp_s)
        if imp_s > 0:
            improved_count += 1
        elif imp_s < 0:
            declined_count += 1
        else:
            unchanged_count += 1

    eligible_count = len(latest_paired_by_child)
    completion_rate = round(len(completed_cycles) / started_count, 4) if started_count else 0.0
    data_quality = TeacherDataQualityDto(
        missing_response_rate=round(total_missing / total_questions, 4) if total_questions else 0.0,
        unclear_response_rate=round(total_unclear / total_questions, 4) if total_questions else 0.0,
    )

    avg_pre = round(sum(pre_scores) / len(pre_scores), 2) if pre_scores else None
    avg_post = round(sum(post_scores) / len(post_scores), 2) if post_scores else None
    avg_imp = round(sum(improvements) / len(improvements), 2) if improvements else None

    min_required = settings.min_eligible_children
    if eligible_count < min_required or avg_imp is None or avg_post is None:
        return TeacherRankingDto(
            teacher_id=teacher_id,
            teacher_name=teacher.display_name if teacher else "Unknown",
            anganwadi_id=anganwadi_id,
            anganwadi_name=anganwadi.name if anganwadi else "Unknown",
            rank=None,
            eligible=False,
            eligibility_reason=(
                f"Insufficient data: requires at least {min_required} eligible children "
                f"(found {eligible_count})."
            ),
            overall_score=None,
            component_scores=None,
            eligible_child_count=eligible_count,
            average_pre_score=avg_pre,
            average_post_score=avg_post,
            average_improvement=avg_imp,
            improved_count=improved_count,
            unchanged_count=unchanged_count,
            declined_count=declined_count,
            completion_rate=completion_rate,
            data_quality=data_quality,
            period=period_label,
            scoring_version=settings.scoring_version,
        )

    # Normalize each component to 0..100 before applying Section 15.1 weights:
    # 50% avg improvement, 20% share improved, 15% post performance, 10% completion, 5% consistency.
    avg_imp_score = round(max(0.0, min(100.0, 50.0 + (avg_imp / 2.0))), 2)
    share_improved_score = round((improved_count / len(improvements)) * 100.0, 2)
    post_perf_score = round(max(0.0, min(100.0, avg_post)), 2)
    completion_score = round(completion_rate * 100.0, 2)
    std_dev = statistics.pstdev(improvements) if len(improvements) > 1 else 0.0
    consistency_score = round(max(0.0, min(100.0, 100.0 - std_dev)), 2)

    overall_score = round(
        0.50 * avg_imp_score
        + 0.20 * share_improved_score
        + 0.15 * post_perf_score
        + 0.10 * completion_score
        + 0.05 * consistency_score,
        2,
    )

    return TeacherRankingDto(
        teacher_id=teacher_id,
        teacher_name=teacher.display_name if teacher else "Unknown",
        anganwadi_id=anganwadi_id,
        anganwadi_name=anganwadi.name if anganwadi else "Unknown",
        rank=None,
        eligible=True,
        eligibility_reason=None,
        overall_score=overall_score,
        component_scores=TeacherComponentScoresDto(
            average_improvement_score=avg_imp_score,
            share_improved_score=share_improved_score,
            post_performance_score=post_perf_score,
            completion_rate_score=completion_score,
            consistency_score=consistency_score,
        ),
        eligible_child_count=eligible_count,
        average_pre_score=avg_pre,
        average_post_score=avg_post,
        average_improvement=avg_imp,
        improved_count=improved_count,
        unchanged_count=unchanged_count,
        declined_count=declined_count,
        completion_rate=completion_rate,
        data_quality=data_quality,
        period=period_label,
        scoring_version=settings.scoring_version,
    )


def list_teacher_rankings(
    db: Session,
    operator_id: uuid.UUID,
    period: str | None = None,
    anganwadi_id: uuid.UUID | None = None,
) -> list[TeacherRankingDto]:
    """Aggregate eligible cycles by snapshot teacher_id and return ranked teacher reports."""
    period_label, cutoff = _period_cutoff(period)

    if anganwadi_id is not None:
        verify_operator_anganwadi_access(db, operator_id, anganwadi_id)
        allowed_awc_ids = [anganwadi_id]
    else:
        allowed_awc_ids = list(
            db.scalars(
                select(OperatorAnganwadiAssignment.anganwadi_id).where(
                    OperatorAnganwadiAssignment.operator_id == operator_id
                )
            ).all()
        )
        if not allowed_awc_ids:
            return []

    stmt = select(AssessmentCycle).where(AssessmentCycle.anganwadi_id.in_(allowed_awc_ids))
    if cutoff is not None:
        stmt = stmt.where(AssessmentCycle.created_at >= cutoff)
    cycles = list(db.scalars(stmt).all())

    # Group by assessment-time snapshot (teacher_id, anganwadi_id)
    grouped: dict[tuple[uuid.UUID, uuid.UUID], list[AssessmentCycle]] = defaultdict(list)
    for cycle in cycles:
        grouped[(cycle.teacher_id, cycle.anganwadi_id)].append(cycle)

    reports = [
        _build_teacher_report(
            db=db,
            teacher_id=t_id,
            anganwadi_id=a_id,
            cycles=t_cycles,
            period_label=period_label,
        )
        for (t_id, a_id), t_cycles in grouped.items()
    ]

    eligible_reports = sorted(
        [r for r in reports if r.eligible and r.overall_score is not None],
        key=lambda r: r.overall_score or 0.0,
        reverse=True,
    )
    for idx, report in enumerate(eligible_reports, start=1):
        report.rank = idx

    ineligible_reports = sorted(
        [r for r in reports if not r.eligible],
        key=lambda r: r.teacher_name,
    )
    return eligible_reports + ineligible_reports


def get_teacher_report(
    db: Session,
    operator_id: uuid.UUID,
    teacher_id: uuid.UUID,
    period: str | None = None,
) -> TeacherRankingDto:
    """Retrieve a single teacher's performance detail within the operator's authorized scope."""
    teacher = db.get(Teacher, teacher_id)
    if teacher is None:
        raise DirectoryNotFoundError("Teacher not found.")

    period_label, _ = _period_cutoff(period)
    rankings = list_teacher_rankings(db=db, operator_id=operator_id, period=period)
    for report in rankings:
        if report.teacher_id == teacher_id:
            return report

    # If the teacher has no cycles in this period, check if the operator is still authorized for them.
    authorized_anganwadi_id = db.scalar(
        select(TeacherAnganwadiAssignment.anganwadi_id)
        .join(
            OperatorAnganwadiAssignment,
            OperatorAnganwadiAssignment.anganwadi_id == TeacherAnganwadiAssignment.anganwadi_id,
        )
        .where(
            TeacherAnganwadiAssignment.teacher_id == teacher_id,
            OperatorAnganwadiAssignment.operator_id == operator_id,
        )
        .limit(1)
    )
    if authorized_anganwadi_id is None:
        raise DirectoryAccessDeniedError("Operator is not authorized for this teacher.")

    return _build_teacher_report(
        db=db,
        teacher_id=teacher_id,
        anganwadi_id=authorized_anganwadi_id,
        cycles=[],
        period_label=period_label,
    )
