import json
import re
import xml.etree.ElementTree as ET
from unittest.mock import patch

from django.core.cache import caches
from django.test import TestCase, override_settings
from persinfo.forms import ContactForm
from persinfo.models import ContactMessage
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


@override_settings(
    SECURE_SSL_REDIRECT=False,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}},
)
class PortfolioViewsTestCase(TestCase):
    def test_home_view_renders_accessibility_nav_and_clean_canonical(self):
        response = self.client.get('/?utm_source=test')
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('href="#main-content" class="skip-link"', html)
        self.assertIn('id="main-content"', html)
        self.assertIn('aria-current="page"', html)
        self.assertRegex(html, r'<link rel="canonical" href="http://testserver/">')
        self.assertLessEqual(len(response.context['projects']), 3)

    def test_projects_view_renders_title_filters_and_tech_pills(self):
        sample_data = {
            'projects': [
                {
                    'id': 1,
                    'title': 'Alpha App',
                    'description': 'First app',
                    'technologies': 'Python, Django',
                    'github_link': '',
                    'live_link': '',
                },
                {
                    'id': 2,
                    'title': 'Beta Bot',
                    'description': 'Second app',
                    'technologies': 'Ansible, Python',
                    'github_link': '',
                    'live_link': '',
                },
            ],
            'skills': [],
        }
        with patch('persinfo.views.load_portfolio_data', return_value=sample_data):
            response = self.client.get('/projects/')

        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('<title>My Projects - Akhil Karwal Portfolio</title>', html)
        self.assertIn('id="tech-filter-bar"', html)
        self.assertEqual(response.context['all_technologies'], ['Ansible', 'Django', 'Python'])
        self.assertIn('data-technologies="|python|django|"', html)
        self.assertIn('<span class="tech-pill">Django</span>', html)

    def test_project_detail_renders_json_ld_tech_pills_and_navigation(self):
        sample_data = {
            'projects': [
                {'id': 1, 'title': 'First <Script>', 'description': 'One', 'technologies': 'Python, Docker'},
                {'id': 2, 'title': 'Second', 'description': 'Two', 'technologies': 'Django'},
                {'id': 3, 'title': 'Third', 'description': 'Three', 'technologies': 'SQL'},
            ],
            'skills': [],
        }
        with patch('persinfo.views.load_portfolio_data', return_value=sample_data):
            first = self.client.get('/project/1/')
            middle = self.client.get('/project/2/')
            last = self.client.get('/project/3/')

        self.assertEqual(first.status_code, 200)
        first_html = first.content.decode('utf-8')
        self.assertNotIn('Previous Project', first_html)
        self.assertIn('Next Project', first_html)
        self.assertIn('<span class="tech-pill">Docker</span>', first_html)

        ld_match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            first_html,
            re.DOTALL,
        )
        self.assertIsNotNone(ld_match)
        schema = json.loads(ld_match.group(1))
        self.assertEqual(schema['@type'], 'CreativeWork')
        self.assertEqual(schema['name'], 'First <Script>')
        self.assertEqual(schema['url'], 'https://akhilkarwal.com/project/1/')
        self.assertEqual(schema['keywords'], ['Python', 'Docker'])

        middle_html = middle.content.decode('utf-8')
        self.assertIn('Previous Project', middle_html)
        self.assertIn('Next Project', middle_html)

        last_html = last.content.decode('utf-8')
        self.assertIn('Previous Project', last_html)
        self.assertNotIn('Next Project', last_html)

    def test_project_detail_returns_404_for_missing_or_malformed_ids(self):
        malformed_data = {
            'projects': [
                {'id': True, 'title': 'Bool ID'},
                {'id': 'bad', 'title': 'String ID'},
                {'id': 5, 'title': 'Valid'},
            ],
            'skills': [],
        }
        with patch('persinfo.views.load_portfolio_data', return_value=malformed_data):
            self.assertEqual(self.client.get('/project/1/').status_code, 404)
            self.assertEqual(self.client.get('/project/999/').status_code, 404)
            self.assertEqual(self.client.get('/project/5/').status_code, 200)

    def test_robots_txt_endpoint(self):
        response = self.client.get('/robots.txt')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'].split(';')[0].strip(), 'text/plain')
        self.assertIn('Sitemap: https://akhilkarwal.com/sitemap.xml', response.content.decode('utf-8'))


@override_settings(
    SECURE_SSL_REDIRECT=False,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}},
)
class ContactViewTestCase(TestCase):
    def test_contact_get_renders_title_and_honeypot(self):
        response = self.client.get('/contact/')
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('<title>Contact - Akhil Karwal Portfolio</title>', html)
        self.assertIn('name="website"', html)
        self.assertEqual(html.count('<h1>'), 1)

    @patch('persinfo.views.send_slack_notification')
    def test_valid_contact_submission_saves_and_notifies(self, mock_slack):
        response = self.client.post('/contact/', {
            'name': 'Jane Developer',
            'email': 'jane@example.com',
            'subject': 'Backend Role',
            'message': 'Would love to discuss a Django project with you.',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('Your message has been sent successfully!', response.content.decode('utf-8'))
        self.assertEqual(ContactMessage.objects.count(), 1)
        mock_slack.assert_called_once_with(
            'Jane Developer',
            'jane@example.com',
            'Backend Role',
            'Would love to discuss a Django project with you.',
        )

    @patch('persinfo.views.send_slack_notification')
    def test_honeypot_spam_returns_fake_success_without_saving(self, mock_slack):
        response = self.client.post('/contact/', {
            'website': 'https://spam.example.com',
            'name': 'Bot',
            'email': 'bot@example.com',
            'subject': 'Hello',
            'message': 'Test message',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('Your message has been sent successfully!', response.content.decode('utf-8'))
        self.assertEqual(ContactMessage.objects.count(), 0)
        mock_slack.assert_not_called()

    @patch('persinfo.views.send_slack_notification')
    def test_invalid_submission_preserves_entered_values(self, mock_slack):
        response = self.client.post('/contact/', {
            'name': 'Jane Developer',
            'email': 'not-an-email',
            'subject': 'Project Question',
            'message': 'Please keep this text.',
        })
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('Please fill in all required fields correctly.', html)
        self.assertIn('value="Jane Developer"', html)
        self.assertIn('value="Project Question"', html)
        self.assertIn('Please keep this text.', html)
        self.assertEqual(ContactMessage.objects.count(), 0)
        mock_slack.assert_not_called()

    @override_settings(
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'ratelimit-test'}}
    )
    def test_contact_post_rate_limit_returns_429(self):
        caches['default'].clear()
        payload = {
            'name': 'Rate Test',
            'email': 'invalid-email',
            'subject': 'Hello',
            'message': 'Testing rate limit.',
        }
        headers = {'HTTP_X_FORWARDED_FOR': '203.0.113.42'}
        for _ in range(5):
            res = self.client.post('/contact/', payload, **headers)
            self.assertEqual(res.status_code, 200)

        blocked = self.client.post('/contact/', payload, **headers)
        self.assertEqual(blocked.status_code, 429)
        self.assertIn('Too Many Requests', blocked.content.decode('utf-8'))


class WwwRedirectMiddlewareTestCase(TestCase):
    @override_settings(
        DEBUG=False,
        ALLOWED_HOSTS=['akhilkarwal.com', 'www.akhilkarwal.com'],
        SECURE_SSL_REDIRECT=False,
    )
    def test_www_host_redirects_301_to_apex_when_debug_false(self):
        response = self.client.get(
            '/projects/?tech=Django',
            HTTP_HOST='www.akhilkarwal.com',
            HTTP_X_FORWARDED_PROTO='https',
        )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], 'https://akhilkarwal.com/projects/?tech=Django')

    @override_settings(
        DEBUG=False,
        ALLOWED_HOSTS=['akhilkarwal.com', 'www.akhilkarwal.com'],
        SECURE_SSL_REDIRECT=False,
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}},
    )
    def test_apex_host_does_not_redirect_when_debug_false(self):
        response = self.client.get(
            '/',
            HTTP_HOST='akhilkarwal.com',
            HTTP_X_FORWARDED_PROTO='https',
        )
        self.assertEqual(response.status_code, 200)

    @override_settings(
        DEBUG=True,
        ALLOWED_HOSTS=['localhost', '127.0.0.1', 'www.akhilkarwal.com'],
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}},
    )
    def test_www_host_does_not_redirect_when_debug_true(self):
        response = self.client.get('/', HTTP_HOST='www.akhilkarwal.com')
        self.assertEqual(response.status_code, 200)

