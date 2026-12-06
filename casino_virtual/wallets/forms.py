import uuid

from django import forms

from transactions.models import Transaction


class WalletAdjustmentForm(forms.Form):
    operation_id = forms.UUIDField(widget=forms.HiddenInput(), initial=uuid.uuid4)
    direction = forms.ChoiceField(
        label="Movimiento",
        choices=(
            (Transaction.Type.CREDIT, "Cargar fichas"),
            (Transaction.Type.DEBIT, "Descontar fichas"),
        ),
    )
    amount = forms.IntegerField(label="Cantidad de fichas", min_value=1)
    reason = forms.CharField(label="Motivo", max_length=500, widget=forms.Textarea(attrs={"rows": 3}))

