from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import is_moderator
from apps.listings.forms import ListingFilterForm, ListingForm, ListingResponseForm
from apps.listings.models import Category, Listing, ListingResponse
from apps.listings.services import (
    archive_or_delete_listing,
    create_listing,
    create_listing_response,
    filter_listings_queryset,
    get_map_markers,
    update_listing,
    update_response_status,
)

_CATALOG_FILTER_PARAMS = (
    "q",
    "category",
    "deal_type",
    "min_price",
    "max_price",
    "sort",
    "bbox",
)


def _get_visible_responses(listing: Listing, user):
    if not user.is_authenticated:
        return listing.responses.none()
    if listing.author_id == user.pk or is_moderator(user):
        return listing.responses.select_related("buyer").order_by("-created_at")
    return listing.responses.filter(buyer=user).select_related("buyer").order_by("-created_at")


def catalog_view(request):
    filter_form = ListingFilterForm(request.GET or None)
    qs = filter_listings_queryset(request.GET)
    page_obj = Paginator(qs, 12).get_page(request.GET.get("page"))
    has_active_filters = any(request.GET.get(param, "").strip() for param in _CATALOG_FILTER_PARAMS)
    show_catalog_filters = has_active_filters or ("q" in request.GET)
    context = {
        "page_obj": page_obj,
        "filter_form": filter_form,
        "categories": Category.objects.order_by("name"),
        "current_query": request.GET.get("q", "").strip(),
        "has_active_filters": has_active_filters,
        "show_catalog_filters": show_catalog_filters,
    }
    return render(request, "listings/catalog.html", context)


@require_GET
def map_markers_view(request):
    markers = get_map_markers(request.GET)
    return JsonResponse({"markers": markers})


@login_required
def listing_create_view(request):
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                listing = create_listing(
                    request.user,
                    form.cleaned_data,
                    files=request.FILES.getlist("images"),
                )
            except ValidationError as exc:
                form.add_error(None, exc.messages[0])
            else:
                messages.success(request, "Объявление создано.")
                return redirect("listings:detail", pk=listing.pk)
    else:
        form = ListingForm()

    return render(request, "listings/form.html", {"form": form, "is_edit": False})


def listing_detail_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category").prefetch_related("images"),
        pk=pk,
    )
    is_author = request.user.is_authenticated and listing.author_id == request.user.pk
    can_manage = is_author or is_moderator(request.user)

    if listing.status != Listing.Status.PUBLISHED and not can_manage:
        raise Http404

    context = {
        "listing": listing,
        "response_form": ListingResponseForm(),
        "responses": _get_visible_responses(listing, request.user),
        "is_author": is_author,
    }
    return render(request, "listings/detail.html", context)


@login_required
def listing_edit_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category").prefetch_related("images"),
        pk=pk,
    )
    if listing.author_id != request.user.pk and not is_moderator(request.user):
        raise PermissionDenied("Нельзя редактировать чужое объявление.")
    if listing.status == Listing.Status.ARCHIVED:
        raise PermissionDenied("Нельзя редактировать архивное объявление.")

    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES, instance=listing)
        if form.is_valid():
            try:
                update_listing(
                    listing,
                    request.user,
                    form.cleaned_data,
                    files=request.FILES.getlist("images"),
                )
            except ValidationError as exc:
                form.add_error(None, exc.messages[0])
            else:
                messages.success(request, "Объявление обновлено.")
                return redirect("listings:detail", pk=listing.pk)
    else:
        form = ListingForm(
            instance=listing,
            initial={"save_as_draft": listing.status == Listing.Status.DRAFT},
        )

    return render(
        request,
        "listings/form.html",
        {"form": form, "is_edit": True, "listing": listing},
    )


@login_required
@require_POST
def listing_delete_view(request, pk: int):
    listing = get_object_or_404(Listing, pk=pk)
    archive_or_delete_listing(listing, request.user)
    messages.info(request, "Объявление перенесено в архив.")
    return redirect("listings:catalog")


@login_required
@require_POST
def respond_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category"),
        pk=pk,
    )
    is_author = listing.author_id == request.user.pk
    if listing.status != Listing.Status.PUBLISHED and not (is_author or is_moderator(request.user)):
        raise Http404

    form = ListingResponseForm(request.POST)
    if form.is_valid():
        try:
            create_listing_response(listing, request.user, form.cleaned_data)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Отклик отправлен продавцу.")
        return redirect("listings:detail", pk=listing.pk)

    context = {
        "listing": listing,
        "response_form": form,
        "responses": _get_visible_responses(listing, request.user),
        "is_author": is_author,
    }
    return render(request, "listings/detail.html", context)


@login_required
@require_POST
def response_status_view(request, pk: int):
    response_obj = get_object_or_404(
        ListingResponse.objects.select_related("listing", "buyer"),
        pk=pk,
    )
    new_status = (request.POST.get("status") or "").strip()
    try:
        update_response_status(response_obj, request.user, new_status)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, "Статус отклика обновлён.")
    return redirect("listings:detail", pk=response_obj.listing_id)
