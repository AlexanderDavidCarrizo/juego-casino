import uuid

from django import forms

from .models import ChipRequest


class ChipRequestForm(forms.Form):
    request_token = forms.UUIDField(widget=forms.HiddenInput(), initial=uuid.uuid4)
    amount = forms.IntegerField(label="Cantidad de fichas", min_value=1)


class RequestReviewForm(forms.Form):
    action = forms.ChoiceField(label="Acción")
    note = forms.CharField(
        label="Nota o motivo",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, request_status, **kwargs):
        super().__init__(*args, **kwargs)
        if request_status == ChipRequest.Status.PENDING:
            actions = (("approve", "Aprobar"), ("reject", "Rechazar"))
        elif request_status == ChipRequest.Status.APPROVED:
            actions = (("complete", "Marcar completada"), ("reject", "Rechazar"))
        else:
            actions = ()
        self.fields["action"].choices = actions

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("action") == "reject" and not cleaned.get("note", "").strip():
            self.add_error("note", "Indicá el motivo del rechazo.")
        return cleaned
