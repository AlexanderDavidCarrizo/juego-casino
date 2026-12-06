import uuid

from django import forms
from django.conf import settings


ROULETTE_SELECTIONS = {
    "number": [(str(number), str(number)) for number in range(37)],
    "color": [("red", "Rojo"), ("black", "Negro")],
    "parity": [("even", "Par"), ("odd", "Impar")],
    "half": [("low", "1–18"), ("high", "19–36")],
    "dozen": [("first", "1.ª docena"), ("second", "2.ª docena"), ("third", "3.ª docena")],
}


class GameBetForm(forms.Form):
    amount = forms.IntegerField(
        label="Importe de la apuesta",
        min_value=1,
        max_value=getattr(settings, "MAX_BET_AMOUNT", 100000),
        widget=forms.NumberInput(attrs={"min": "1", "step": "1", "inputmode": "numeric"}),
    )
    request_token = forms.UUIDField(widget=forms.HiddenInput())
    bet_type = forms.ChoiceField(label="Tipo de apuesta")
    selection = forms.ChoiceField(label="Selección", required=False)

    def __init__(self, *args, game_code, **kwargs):
        self.game_code = game_code
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial.setdefault("request_token", uuid.uuid4())

        if game_code == "roulette":
            self.fields["bet_type"].choices = [
                ("number", "Número"), ("color", "Color"), ("parity", "Par o impar"),
                ("half", "Mitad"), ("dozen", "Docena"),
            ]
            selected_type = self.data.get("bet_type") if self.is_bound else self.initial.get("bet_type", "number")
            selected_type = selected_type if selected_type in ROULETTE_SELECTIONS else "number"
            self.fields["selection"].choices = ROULETTE_SELECTIONS[selected_type]
            self.fields["selection"].required = True
        elif game_code == "dice":
            self.fields["bet_type"].choices = [
                ("under_7", "Menos de 7"), ("exact_7", "Exactamente 7"), ("over_7", "Más de 7"),
            ]
            self.fields.pop("selection")
        else:
            self.fields["bet_type"].choices = [("spin", "Giro")]
            self.fields.pop("selection")

    def clean(self):
        cleaned = super().clean()
        if self.game_code == "slots":
            cleaned["bet_type"] = "spin"
            cleaned["selection"] = "payline"
        elif self.game_code == "dice" and cleaned.get("bet_type"):
            cleaned["selection"] = cleaned["bet_type"]
        return cleaned

    def selection_options(self):
        return {key: values for key, values in ROULETTE_SELECTIONS.items()}
