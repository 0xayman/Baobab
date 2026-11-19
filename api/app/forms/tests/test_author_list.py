"""The author's list of their responses: each paper's title and decision."""
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class AuthorListTest(PaperDecisionTestCase):

    def _my_papers(self):
        status, data = self._json('get', '/api/v1/forms/{}/responses'.format(self.paper_form_id),
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        return {r['id']: r for r in data['responses']}

    def test_each_paper_shows_its_title_and_decision(self):
        self.seed_static_data()
        second_paper = self._submit_paper('Another paper')
        self._revise_paper('Revised title')
        self._decide('ACCEPT_W_REVISION', self.paper_id)

        papers = self._my_papers()
        self.assertEqual(papers[self.paper_id]['title'], 'Revised title')
        self.assertEqual(papers[self.paper_id]['decision']['status'], 'ACCEPT_W_REVISION')
        self.assertEqual(papers[self.paper_id]['decision']['version'], 2)
        self.assertEqual(papers[second_paper]['title'], 'Another paper')
        self.assertIsNone(papers[second_paper]['decision'])

    def test_a_changed_decision_shows_the_newest(self):
        self.seed_static_data()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._my_papers()[self.paper_id]['decision']['status'], 'ACCEPTED')

    def test_other_authors_papers_are_not_listed(self):
        self.seed_static_data()
        self._decide('REJECTED', self.paper_id)
        other = self.add_user('other@example.com', 'Otto', 'Other', password='pw')
        headers = self.get_auth_header_for('other@example.com', 'pw')
        status, data = self._json('get', '/api/v1/forms/{}/responses'.format(self.paper_form_id), headers)
        self.assertEqual(status, 200)
        self.assertEqual(data['responses'], [])
