from django import forms

from apps.listings.models import Category, Listing, ListingResponse


class ListingForm(forms.ModelForm):
    save_as_draft = forms.BooleanField(
        required=False,
        label="Сохранить как черновик",
    )

    class Meta:
        model = Listing
        fields = (
            "title",
            "category",
            "deal_type",
            "price",
            "description",
            "address_text",
            "latitude",
            "longitude",
        )

    def clean_title(self) -> str:
        title = " ".join(self.cleaned_data["title"].replace("\r", " ").replace("\n", " ").split())
        if len(title) < 3:
            raise forms.ValidationError("Заголовок должен содержать не менее 3 символов.")
        return title

    def clean_description(self) -> str:
        description = self.cleaned_data["description"].strip()
        if len(description) < 10:
            raise forms.ValidationError("Описание должно содержать не менее 10 символов.")
        return description

    def clean_address_text(self) -> str:
        address_text = self.cleaned_data["address_text"].strip()
        if not address_text:
            raise forms.ValidationError("Укажите адрес или ориентир.")
        return address_text

    def clean_price(self):
        price = self.cleaned_data.get("price")
        if price is not None and price < 0:
            raise forms.ValidationError("Цена не может быть отрицательной.")
        return price

    def clean_latitude(self) -> float:
        latitude = self.cleaned_data["latitude"]
        if latitude < -90 or latitude > 90:
            raise forms.ValidationError("Широта должна быть в диапазоне от -90 до 90.")
        return latitude

    def clean_longitude(self) -> float:
        longitude = self.cleaned_data["longitude"]
        if longitude < -180 or longitude > 180:
            raise forms.ValidationError("Долгота должна быть в диапазоне от -180 до 180.")
        return longitude

    def clean(self):
        cleaned_data = super().clean()
        deal_type = cleaned_data.get("deal_type")
        price = cleaned_data.get("price")
        if deal_type == Listing.DealType.FREE and price not in (None, 0):
            self.add_error(
                "price",
                "Для объявления «Отдам даром» цена должна быть пустой или равной 0.",
            )
        return cleaned_data


class ListingFilterForm(forms.Form):
    SORT_CHOICES = (
        ("newest", "Сначала новые"),
        ("price_asc", "Сначала дешевле"),
        ("price_desc", "Сначала дороже"),
    )

    q = forms.CharField(required=False, label="Поиск")
    category = forms.ModelChoiceField(
        queryset=Category.objects.order_by("name"),
        to_field_name="slug",
        required=False,
        label="Категория",
        empty_label="Все категории",
    )
    deal_type = forms.ChoiceField(
        choices=[("", "Все типы"), *Listing.DealType.choices],
        required=False,
        label="Тип сделки",
    )
    min_price = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=12,
        decimal_places=2,
        label="Цена от",
    )
    max_price = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=12,
        decimal_places=2,
        label="Цена до",
    )
    sort = forms.ChoiceField(
        choices=[("", "По умолчанию"), *SORT_CHOICES],
        required=False,
        label="Сортировка",
    )
    bbox = forms.CharField(required=False, label="Область карты")


class ListingResponseForm(forms.ModelForm):
    class Meta:
        model = ListingResponse
        fields = ("offered_price", "contact_info", "message")

    def clean_offered_price(self):
        offered_price = self.cleaned_data.get("offered_price")
        if offered_price is not None and offered_price < 0:
            raise forms.ValidationError("Предложенная цена не может быть отрицательной.")
        return offered_price

    def clean_contact_info(self) -> str:
        contact_info = self.cleaned_data["contact_info"].strip()
        if not contact_info:
            raise forms.ValidationError("Укажите контактные данные.")
        return contact_info

    def clean_message(self) -> str:
        message = self.cleaned_data["message"].strip()
        if not message:
            raise forms.ValidationError("Введите сообщение продавцу.")
        return message
