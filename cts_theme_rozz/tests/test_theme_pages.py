from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeRozzPages(HttpCase):
    """Check that the pages added by Theme Rozz are available and render."""

    def test_page_templates_exist(self):
        for xml_id in (
            'cts_theme_rozz.rozz_about_page',
            'cts_theme_rozz.rozz_services_page',
            'cts_theme_rozz.rozz_project_page',
            'cts_theme_rozz.rozz_team_page',
        ):
            with self.subTest(xml_id=xml_id):
                self.assertTrue(self.env.ref(xml_id, raise_if_not_found=False))

    def test_theme_pages_render(self):
        for path in (
            '/about_theme_rozz',
            '/services_theme_rozz',
            '/project_theme_rozz',
            '/team_theme_rozz',
            '/contactus',
        ):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)

    def test_contact_form_template(self):
        """The contact form is wired to the website form controller."""
        view = self.env.ref('cts_theme_rozz.rozz_contactus_form')
        arch = view.arch
        self.assertIn('id="contactus_form"', arch)
        self.assertIn('action="/website/form/"', arch)
        self.assertIn('data-model_name="mail.mail"', arch)
        self.assertIn('name="email_from"', arch)
        self.assertIn('name="subject"', arch)

    def test_banner_snippet_and_counter(self):
        """The banner snippet is registered and holds the four counters."""
        snippet = self.env.ref('cts_theme_rozz.s_rozz_banner')
        for attr in (
            'data-exp-count',
            'data-happy-count',
            'data-project-count',
            'data-active-count',
        ):
            with self.subTest(attr=attr):
                self.assertIn(attr, snippet.arch)
        self.assertIn('counter-area', snippet.arch)
        registration = self.env.ref('cts_theme_rozz.cts_theme_rozz_banner')
        self.assertIn('cts_theme_rozz.s_rozz_banner', registration.arch)

