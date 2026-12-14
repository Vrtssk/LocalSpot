from django import forms

from apps.moderation.models import Report


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ("reason", "comment")
        widgets = {
            "reason": forms.Select(attrs={"class": "form-select"}),
            "comment": forms.Textarea(attrs={"rows": 3, "class": "form-control"}),
        }

    def clean_comment(self) -> str:
        return (self.cleaned_data.get("comment") or "").strip()


class ModerationDecisionForm(forms.Form):
    DECISION_CHOICES = (
        ("approve", "Одобрить"),
        ("published", "Одобрить"),
        ("reject", "Отклонить"),
        ("rejected", "Отклонить"),
    )

    decision = forms.ChoiceField(choices=DECISION_CHOICES, label="Решение")
    rejection_reason = forms.CharField(
        max_length=300,
        required=False,
        label="Причина отклонения",
    )

    def clean_rejection_reason(self) -> str:
        return (self.cleaned_data.get("rejection_reason") or "").strip()

    def clean(self):
        cleaned_data = super().clean()
        raw_decision = cleaned_data.get("decision")
        if raw_decision in {"approve", "published"}:
            cleaned_data["decision"] = "approve"
        elif raw_decision in {"reject", "rejected"}:
            cleaned_data["decision"] = "reject"
            if not cleaned_data.get("rejection_reason"):
                self.add_error("rejection_reason", "Укажите причину отклонения объявления.")
        return cleaned_data
