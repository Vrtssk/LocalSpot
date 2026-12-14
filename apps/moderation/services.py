from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.decorators import is_moderator
from apps.listings.models import Listing
from apps.moderation.models import Report


def create_report(listing: Listing, reporter, data: dict) -> Report:
    if listing.status != Listing.Status.PUBLISHED:
        raise ValidationError("Пожаловаться можно только на опубликованное объявление.")
    if listing.author_id == reporter.pk:
        raise ValidationError("Нельзя отправить жалобу на собственное объявление.")
    if Report.objects.filter(listing=listing, reporter=reporter).exists():
        raise ValidationError("Вы уже отправляли жалобу на это объявление.")

    try:
        with transaction.atomic():
            return Report.objects.create(
                listing=listing,
                reporter=reporter,
                status=Report.Status.OPEN,
                reason=data["reason"],
                comment=(data.get("comment") or "").strip(),
            )
    except IntegrityError as exc:
        raise ValidationError("Вы уже отправляли жалобу на это объявление.") from exc


def approve_listing(listing: Listing, moderator) -> Listing:
    if not is_moderator(moderator):
        raise PermissionDenied("Недостаточно прав для модерации.")

    now = timezone.now()
    with transaction.atomic():
        listing.status = Listing.Status.PUBLISHED
        listing.rejection_reason = ""
        listing.reviewed_by = moderator
        listing.reviewed_at = now
        listing.save(
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )
    return listing


def reject_listing(listing: Listing, moderator, rejection_reason: str) -> Listing:
    if not is_moderator(moderator):
        raise PermissionDenied("Недостаточно прав для модерации.")

    reason = (rejection_reason or "").strip()
    if not reason:
        raise ValidationError("Укажите причину отклонения объявления.")

    now = timezone.now()
    with transaction.atomic():
        listing.status = Listing.Status.REJECTED
        listing.rejection_reason = reason
        listing.reviewed_by = moderator
        listing.reviewed_at = now
        listing.save(
            update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )
    return listing


def resolve_report(
    report: Report,
    moderator,
    decision: str,
    hide_listing: bool = False,
) -> Report:
    if not is_moderator(moderator):
        raise PermissionDenied("Недостаточно прав для модерации.")

    decision_map = {
        "resolve": Report.Status.RESOLVED,
        Report.Status.RESOLVED: Report.Status.RESOLVED,
        "dismiss": Report.Status.DISMISSED,
        Report.Status.DISMISSED: Report.Status.DISMISSED,
    }
    normalized = decision_map.get((decision or "").strip())
    if normalized is None:
        raise ValidationError("Недопустимое решение по жалобе.")

    now = timezone.now()
    with transaction.atomic():
        updated = Report.objects.filter(
            pk=report.pk,
            status=Report.Status.OPEN,
        ).update(
            status=normalized,
            resolved_by=moderator,
            resolved_at=now,
        )
        if updated == 0:
            raise ValidationError("Эта жалоба уже была обработана.")

        report.status = normalized
        report.resolved_by = moderator
        report.resolved_at = now

        if normalized == Report.Status.RESOLVED and hide_listing:
            listing = report.listing
            listing.status = Listing.Status.ARCHIVED
            listing.reviewed_by = moderator
            listing.reviewed_at = now
            listing.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
    return report
