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
