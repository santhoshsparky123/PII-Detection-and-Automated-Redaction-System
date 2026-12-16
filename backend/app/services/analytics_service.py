"""PostgreSQL-backed, user-scoped analytics and history computation."""

import uuid
from collections import Counter, defaultdict
from typing import List

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import ActivityLog, Analysis, Document, PiiEntity, RedactedFile
from app.schemas.analytics import (
    AnalyticsSummaryResponse,
    CategoryCount,
    ConfidenceBucket,
    DistributionResponse,
    HistoryItem,
    HistoryResponse,
    SourceCount,
    TimeSeriesPoint,
)
from app.schemas.users import ActivityLogItem, StorageStatsResponse
from app.utils.entity_registry import ENTITY_REGISTRY


class AnalyticsService:
    """Computes dashboard statistics, storage usage, and history from PostgreSQL for a single user."""

    def __init__(self, db: Session, user_id: uuid.UUID) -> None:
        self.db = db
        self.user_id = user_id

    def get_summary(self) -> AnalyticsSummaryResponse:
        total_docs = self.db.execute(
            select(func.count(Document.id)).where(Document.user_id == self.user_id)
        ).scalar_one()

        analyses = self.db.execute(
            select(
                Analysis.id,
                Analysis.status,
                Analysis.total_entities,
                Analysis.selected_entities,
                Analysis.processing_time_ms,
                Analysis.review_revision,
            ).where(Analysis.user_id == self.user_id)
        ).all()

        completed_or_review = [a for a in analyses if a.status in ("PENDING_REVIEW", "COMPLETED")]
        total_detected = sum(int(a.total_entities or 0) for a in completed_or_review)
        pending_review = sum(1 for a in analyses if a.status == "PENDING_REVIEW")
        times = [float(a.processing_time_ms) for a in completed_or_review if a.processing_time_ms is not None]
        avg_time = round(sum(times) / len(times), 2) if times else 0.0

        verified_analysis_ids = set(
            self.db.execute(
                select(RedactedFile.analysis_id)
                .where(
                    RedactedFile.user_id == self.user_id,
                    RedactedFile.verification_status == "PASSED",
                )
                .distinct()
            ).scalars().all()
        )
        total_redacted = sum(
            int(a.selected_entities or 0) for a in completed_or_review if a.id in verified_analysis_ids
        )

        return AnalyticsSummaryResponse(
            total_documents=int(total_docs or 0),
            total_entities_detected=total_detected,
            total_entities_redacted=total_redacted,
            pending_review_count=pending_review,
            average_processing_time_ms=avg_time,
            verified_exports_count=len(verified_analysis_ids),
        )

    def get_distribution(self) -> DistributionResponse:
        analyses = self.db.execute(
            select(Analysis.id, Analysis.created_at, Analysis.total_entities)
            .where(
                Analysis.user_id == self.user_id,
                Analysis.status.in_(("PENDING_REVIEW", "COMPLETED")),
            )
        ).all()

        time_buckets: dict[str, dict] = defaultdict(lambda: {"documents": 0, "entities": 0})
        for a in analyses:
            bucket_key = a.created_at.strftime("%H:%M")
            time_buckets[bucket_key]["documents"] += 1
            time_buckets[bucket_key]["entities"] += int(a.total_entities or 0)

        entity_rows = self.db.execute(
            select(PiiEntity.entity_type, PiiEntity.detection_source, PiiEntity.confidence_tier)
            .join(Analysis, PiiEntity.analysis_id == Analysis.id)
            .where(Analysis.user_id == self.user_id)
        ).all()

        cat_counts: Counter = Counter()
        source_counts: Counter = Counter()
        conf_counts: Counter = Counter()

        for row in entity_rows:
            cat_counts[row.entity_type] += 1
            source_counts[row.detection_source] += 1
            conf_counts[row.confidence_tier] += 1

        by_category: List[CategoryCount] = []
        for cat, cnt in cat_counts.most_common():
            info = ENTITY_REGISTRY.get(cat)
            by_category.append(
                CategoryCount(
                    category=cat,
                    display_name=info.display_name if info else cat,
                    count=cnt,
                    color=info.color if info else "#6366F1",
                )
            )

        by_source = [SourceCount(source=src, count=cnt) for src, cnt in source_counts.most_common()]
        tier_order = ["high", "medium", "low", "pattern", "manual"]
        by_confidence = [
            ConfidenceBucket(tier=t, count=conf_counts.get(t, 0))
            for t in tier_order
            if conf_counts.get(t, 0) > 0
        ]
        over_time = [
            TimeSeriesPoint(
                timestamp=k,
                label=k,
                documents=v["documents"],
                entities=v["entities"],
            )
            for k, v in sorted(time_buckets.items())
        ]

        return DistributionResponse(
            by_category=by_category,
            by_source=by_source,
            by_confidence=by_confidence,
            over_time=over_time,
        )

    def get_history(self) -> HistoryResponse:
        rows = self.db.execute(
            select(Analysis, Document.input_type)
            .join(Document, Analysis.document_id == Document.id)
            .where(Analysis.user_id == self.user_id)
            .order_by(Analysis.created_at.desc())
            .limit(100)
        ).all()

        export_rows = self.db.execute(
            select(
                RedactedFile.analysis_id,
                RedactedFile.review_revision,
                RedactedFile.output_format,
                RedactedFile.verification_status,
            ).where(RedactedFile.user_id == self.user_id)
        ).all()

        export_map: dict[tuple, list[tuple[str, str]]] = defaultdict(list)
        for er in export_rows:
            export_map[(er.analysis_id, er.review_revision)].append((er.output_format, er.verification_status))

        items: List[HistoryItem] = []
        for a, input_type in rows:
            exps = export_map.get((a.id, a.review_revision), [])
            formats = sorted({fmt for fmt, _ in exps})
            ver_passed: bool | None = None
            if exps:
                ver_passed = all(st == "PASSED" for _, st in exps)

            ui_status = (
                "ready"
                if a.status in ("PENDING_REVIEW", "COMPLETED")
                else "failed"
                if a.status == "FAILED"
                else a.status.lower()
            )
            items.append(
                HistoryItem(
                    analysis_id=str(a.id),
                    title=a.title,
                    input_format=input_type.lower(),
                    created_at=a.created_at,
                    processing_time_ms=a.processing_time_ms,
                    total_entities=a.total_entities,
                    selected_entities=a.selected_entities,
                    status=ui_status,
                    verification_passed=ver_passed,
                    redacted_formats_ready=formats,
                )
            )
        return HistoryResponse(items=items)

    def get_storage_stats(self) -> StorageStatsResponse:
        settings = get_settings()
        doc_row = self.db.execute(
            select(func.count(Document.id), func.coalesce(func.sum(Document.file_size), 0))
            .where(Document.user_id == self.user_id)
        ).one()
        red_row = self.db.execute(
            select(func.count(RedactedFile.id), func.coalesce(func.sum(RedactedFile.file_size), 0))
            .where(RedactedFile.user_id == self.user_id)
        ).one()
        d_bytes = int(doc_row[1] or 0)
        r_bytes = int(red_row[1] or 0)
        return StorageStatsResponse(
            documents_bytes=d_bytes,
            redacted_files_bytes=r_bytes,
            total_bytes=d_bytes + r_bytes,
            limit_bytes=settings.max_user_storage_bytes,
            document_count=int(doc_row[0] or 0),
            redacted_file_count=int(red_row[0] or 0),
        )

    def get_activity(self, limit: int = 30) -> List[ActivityLogItem]:
        rows = self.db.execute(
            select(ActivityLog)
            .where(ActivityLog.user_id == self.user_id)
            .order_by(ActivityLog.created_at.desc())
            .limit(limit)
        ).scalars().all()
        return [
            ActivityLogItem(
                id=str(r.id),
                action=r.action,
                resource_type=r.resource_type,
                resource_id=r.resource_id,
                status=r.status,
                metadata=r.metadata_json or {},
                created_at=r.created_at,
            )
            for r in rows
        ]
