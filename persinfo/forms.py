import re
from django import forms
from .models import ContactMessage

_CYRILLIC_RE = re.compile(r'[\u0400-\u04FF]')
_HTML_LINK_RE = re.compile(r'<a\s|href=|\[url\]|\[url=|http://|https://', re.IGNORECASE)
_SPAM_KEYWORDS = (
    'betting', 'casino', 'bookmaker', '1xbet', 'crypto', 'seo', 'traffic',
    'porn', 'sex', 'dating', 'jackpot', 'viagra', 'cialis', 'invest', 'gambling',
    'btc', 'withdraw', 'girls', 'is.gd', 'yt.vu', 'bit.ly', 't.me', 'binance', 'usdt',
    'investment',
)
_SPAM_EMAIL_TLDS = ('.ru', '.su', '.cn', '.top', '.xyz', '.info')


class ContactForm(forms.ModelForm):
    # Honeypot field - must be left blank by humans
    website = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'style': 'display:none;', 'autocomplete': 'off', 'tabindex': '-1'}),
        label=''
    )

    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'subject', 'message']

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('website'):
            raise forms.ValidationError("Spam detected.")

        name = cleaned_data.get('name', '')
        subject = cleaned_data.get('subject', '')
        message = cleaned_data.get('message', '')

        if any(_CYRILLIC_RE.search(field) for field in (name, subject, message)):
            raise forms.ValidationError("Spam detected.")

        if _HTML_LINK_RE.search(name) or _HTML_LINK_RE.search(subject):
            raise forms.ValidationError("Spam detected.")

        message_lower = message.lower()
        if any(tag in message_lower for tag in ('<a ', 'href=', '[url=')):
            raise forms.ValidationError("Spam detected.")

        subject_lower = subject.lower()
        if any(kw in message_lower or kw in subject_lower for kw in _SPAM_KEYWORDS):
            raise forms.ValidationError("Spam detected.")

        if message_lower.count('http://') + message_lower.count('https://') > 1:
            raise forms.ValidationError("Spam detected.")

        email = cleaned_data.get('email', '').lower()
        if email.endswith(_SPAM_EMAIL_TLDS):
            raise forms.ValidationError("Spam detected.")

        return cleaned_data

