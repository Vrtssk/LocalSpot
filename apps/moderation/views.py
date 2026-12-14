from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import moderator_required
from apps.listings.models import Listing
from apps.moderation.forms import ModerationDecisionForm, ReportForm
from apps.moderation.models import Report
from apps.moderation.services import (
    approve_listing,
    create_report,
    reject_listing,
    resolve_report,
)


@login_required
def report_create_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category"),
        pk=pk,
    )
    if listing.status != Listing.Status.PUBLISHED:
        raise Http404

    if request.method == "POST":
        form = ReportForm(request.POST)
        if form.is_valid():
            try:
                create_report(listing, request.user, form.cleaned_data)
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
            else:
                messages.success(request, "Жалоба отправлена модераторам.")
            return redirect("listings:detail", pk=listing.pk)
    else:
        form = ReportForm()

    return render(
        request,
        "moderation/report_form.html",
        {"form": form, "listing": listing},
    )


@moderator_required
def moderation_queue_view(request):
    pending_listings = (
        Listing.objects.filter(status=Listing.Status.PENDING_MODERATION)
        .select_related("author", "category")
        .prefetch_related("images")
        .order_by("created_at")
    )
    open_reports_count = Report.objects.filter(status=Report.Status.OPEN).count()
    context = {
        "pending_listings": pending_listings,
        "decision_form": ModerationDecisionForm(),
        "open_reports_count": open_reports_count,
    }
    return render(request, "moderation/queue.html", context)


@moderator_required
@require_POST
def listing_decision_view(request, pk: int):
    listing = get_object_or_404(Listing, pk=pk)
    version = request.POST.get("version")
    if version and version != listing.updated_at.isoformat():
        messages.error(request, "Объявление изменилось. Проверьте новую версию.")
        return redirect("moderation:queue")

    raw_decision = (
        request.POST.get("decision")
        or request.POST.get("action")
        or request.POST.get("status")
        or ""
    ).strip()
    raw_reason = (request.POST.get("rejection_reason") or request.POST.get("reason") or "").strip()

    form = ModerationDecisionForm(data={"decision": raw_decision, "rejection_reason": raw_reason})
    if not form.is_valid():
        error_list = [err for errs in form.errors.values() for err in errs]
        messages.error(
            request,
            error_list[0] if error_list else "Проверьте корректность решения модерации.",
        )
        return redirect("moderation:queue")

    try:
        if form.cleaned_data["decision"] == "approve":
            approve_listing(listing, request.user)
            messages.success(request, f"Объявление «{listing.title}» опубликовано.")
        else:
            reject_listing(listing, request.user, form.cleaned_data["rejection_reason"])
            messages.info(request, f"Объявление «{listing.title}» отклонено.")
    except ValidationError as exc:
        messages.error(request, exc.messages[0])

    return redirect("moderation:queue")


@moderator_required
def moderation_reports_view(request):
    open_reports = (
        Report.objects.filter(status=Report.Status.OPEN)
        .select_related("listing", "listing__author", "reporter")
        .order_by("created_at")
    )
    pending_count = Listing.objects.filter(status=Listing.Status.PENDING_MODERATION).count()
    context = {
        "reports": open_reports,
        "pending_count": pending_count,
    }
    return render(request, "moderation/reports.html", context)


@moderator_required
@require_POST
def report_resolve_view(request, pk: int):
    report = get_object_or_404(Report.objects.select_related("listing"), pk=pk)
    raw_decision = (
        request.POST.get("decision")
        or request.POST.get("status")
        or request.POST.get("action")
        or ""
    ).strip()
    hide_listing = request.POST.get("hide_listing") in {"1", "true", "True", "on", "yes"}

    try:
        resolve_report(report, request.user, raw_decision, hide_listing=hide_listing)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, "Жалоба обработана.")

    return redirect("moderation:reports")
