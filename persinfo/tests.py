import xml.etree.ElementTree as ET
from unittest.mock import patch

from django.test import TestCase, override_settings
from persinfo.forms import ContactForm
from persinfo.views import load_portfolio_data

class ContactFormSpamTestCase(TestCase):
    def test_valid_submission_allowed(self):
        """Test that a standard, clean, English contact submission is valid."""
        form_data = {
            'name': 'John Doe',
            'email': 'johndoe@example.com',
            'subject': 'Inquiry about Django Development',
            'message': 'Hello, I would love to talk about building a website. Thank you!'
        }
        form = ContactForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_cyrillic_spam_rejected(self):
        """Test that Cyrillic text (common Russian spam) is detected and rejected."""
        # Cyrillic in name
        form = ContactForm(data={
            'name': 'Иван',
            'email': 'bot@yandex.ru',
            'subject': 'Important',
            'message': 'This is a test message.'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('Spam detected.', form.errors.get('__all__', []))

        # Cyrillic in subject
        form = ContactForm(data={
            'name': 'Spam Bot',
            'email': 'bot@yandex.ru',
            'subject': 'быстрый исправление',
            'message': 'This is a test message.'
        })
        self.assertFalse(form.is_valid())

        # Cyrillic in message
        form = ContactForm(data={
            'name': 'Spam Bot',
            'email': 'bot@yandex.ru',
            'subject': 'Important',
            'message': 'Срочный ремонтные работы машин-автоматов'
        })
        self.assertFalse(form.is_valid())

    def test_html_links_in_message_rejected(self):
        """Test that HTML anchor tags or href links in the message trigger spam detection."""
        form = ContactForm(data={
            'name': 'rembytexBX',
            'email': 'remontbytex@yandex.ru',
            'subject': 'быстрый исправление стирального оборудования',
            'message': 'Hello, look at <a href="http://spam-link.com">Click Here</a>'
        })
        self.assertFalse(form.is_valid())

    def test_url_in_name_rejected(self):
        """Test that websites/URLs in the name field are blocked as spam."""
        form = ContactForm(data={
            'name': 'http://spam-name.ru',
            'email': 'spammer@yandex.ru',
            'subject': 'Hello',
            'message': 'This is a standard message without links.'
        })
        self.assertFalse(form.is_valid())


SITEMAP_NS = 'http://www.sitemaps.org/schemas/sitemap/0.9'


@override_settings(
    SECURE_SSL_REDIRECT=False,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}},
)
class SitemapViewTestCase(TestCase):
    def _parse_locs(self, response):
        root = ET.fromstring(response.content)
        self.assertEqual(root.tag, f'{{{SITEMAP_NS}}}urlset')
        return [
            loc.text
            for loc in root.findall(f'{{{SITEMAP_NS}}}url/{{{SITEMAP_NS}}}loc')
        ]

    def test_sitemap_returns_valid_xml_with_canonical_and_project_urls(self):
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'].split(';')[0].strip(), 'application/xml')

        locs = self._parse_locs(response)
        self.assertEqual(len(locs), len(set(locs)))
        for loc in locs:
            self.assertTrue(loc.startswith('https://akhilkarwal.com/'), f'Unexpected origin in {loc}')
            self.assertNotIn('www.', loc)

        expected_locs = [
            'https://akhilkarwal.com/',
            'https://akhilkarwal.com/projects/',
            'https://akhilkarwal.com/contact/',
        ]
        for project in load_portfolio_data().get('projects', []):
            expected_locs.append(f"https://akhilkarwal.com/project/{project['id']}/")

        self.assertEqual(locs, expected_locs)

    def test_sitemap_updates_dynamically_from_portfolio_data(self):
        updated_data = {
            'projects': [
                {'id': 10, 'title': 'Added Project A'},
                {'id': 42, 'title': 'Added Project B'},
            ],
            'skills': [],
        }
        with patch('persinfo.views.load_portfolio_data', return_value=updated_data):
            response = self.client.get('/sitemap.xml')

        self.assertEqual(response.status_code, 200)
        locs = self._parse_locs(response)
        self.assertEqual(
            locs,
            [
                'https://akhilkarwal.com/',
                'https://akhilkarwal.com/projects/',
                'https://akhilkarwal.com/contact/',
                'https://akhilkarwal.com/project/10/',
                'https://akhilkarwal.com/project/42/',
            ],
        )

        with patch('persinfo.views.load_portfolio_data', return_value={'projects': [], 'skills': []}):
            empty_response = self.client.get('/sitemap.xml')

        self.assertEqual(empty_response.status_code, 200)
        self.assertEqual(
            self._parse_locs(empty_response),
            [
                'https://akhilkarwal.com/',
                'https://akhilkarwal.com/projects/',
                'https://akhilkarwal.com/contact/',
            ],
        )

    def test_sitemap_skips_invalid_and_duplicate_project_ids(self):
        malformed_data = {
            'projects': [
                {'id': 7},
                {'id': 7},
                {'id': None},
                {'id': 'not-a-number'},
                {'id': -1},
                {'id': True},
                {},
            ],
            'skills': [],
        }
        with patch('persinfo.views.load_portfolio_data', return_value=malformed_data):
            response = self.client.get('/sitemap.xml')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self._parse_locs(response),
            [
                'https://akhilkarwal.com/',
                'https://akhilkarwal.com/projects/',
                'https://akhilkarwal.com/contact/',
                'https://akhilkarwal.com/project/7/',
            ],
        )

