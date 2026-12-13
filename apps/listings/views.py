from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.decorators import is_moderator
from apps.listings.forms import ListingFilterForm, ListingForm, ListingResponseForm
from apps.listings.models import Category, Listing
from apps.listings.services import (
    archive_or_delete_listing,
    create_listing,
    filter_listings_queryset,
    update_listing,
)


def catalog_view(request):
    filter_form = ListingFilterForm(request.GET or None)
    qs = filter_listings_queryset(request.GET)
    page_obj = Paginator(qs, 12).get_page(request.GET.get("page"))
    context = {
        "page_obj": page_obj,
        "filter_form": filter_form,
        "categories": Category.objects.order_by("name"),
        "current_query": request.GET.get("q", "").strip(),
    }
    return render(request, "listings/catalog.html", context)


@login_required
def listing_create_view(request):
    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES)
        if form.is_valid():
            listing = create_listing(request.user, form.cleaned_data, files=request.FILES)
            messages.success(request, "Объявление создано.")
            return redirect("listings:detail", pk=listing.pk)
    else:
        form = ListingForm()

    return render(request, "listings/form.html", {"form": form, "is_edit": False})


def listing_detail_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category"),
        pk=pk,
    )
    is_author = request.user.is_authenticated and listing.author_id == request.user.pk
    can_manage = is_author or is_moderator(request.user)

    if listing.status != Listing.Status.PUBLISHED and not can_manage:
        raise Http404

    responses = (
        listing.responses.select_related("buyer").order_by("-created_at")
        if can_manage
        else listing.responses.none()
    )
    context = {
        "listing": listing,
        "response_form": ListingResponseForm(),
        "responses": responses,
        "is_author": is_author,
    }
    return render(request, "listings/detail.html", context)


@login_required
def listing_edit_view(request, pk: int):
    listing = get_object_or_404(
        Listing.objects.select_related("author", "category"),
        pk=pk,
    )
    if listing.author_id != request.user.pk and not is_moderator(request.user):
        raise PermissionDenied("Нельзя редактировать чужое объявление.")

    if request.method == "POST":
        form = ListingForm(request.POST, request.FILES, instance=listing)
        if form.is_valid():
            update_listing(listing, request.user, form.cleaned_data, files=request.FILES)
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
