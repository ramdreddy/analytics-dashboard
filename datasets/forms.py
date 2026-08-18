from django import forms

from .validators import validate_upload


class UploadForm(forms.Form):
    file = forms.FileField(
        validators=[validate_upload],
        widget=forms.ClearableFileInput(attrs={"accept": ".csv"}),
    )
    name = forms.CharField(
        max_length=120,
        required=False,
        help_text="Defaults to the filename.",
        widget=forms.TextInput(attrs={"placeholder": "Q3 sales"}),
    )
