"""Review answers shared with the author: GET .../responses/<id>/review-comments."""
import json

from app import db
from app.forms.models import FormQuestion
from app.forms.shared_reviews import validate_question_settings
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase


class SharedReviewsTest(PaperDecisionTestCase):

    def _share_comments(self, shared=True):
        question = db.session.query(FormQuestion).get(self.comments_id)
        question.settings = {'visible_to_applicant': shared}
        db.session.commit()

    def _review(self, email, headers, text):
        status, data = self._assign(email)
        self.assertEqual(status, 201, data)
        review_id = data['review_response_id']
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.review_form_id), headers,
            {'response_id': review_id, 'answers': [{'question_id': self.comments_id, 'value': text}]})
        self.assertEqual(status, 200, data)
        status, data = self._submit_review(review_id, headers)
        self.assertEqual(status, 200, data)

    def _comments(self, headers=None):
        response = self.app.get(
            '/api/v1/forms/{}/responses/{}/review-comments'.format(self.paper_form_id, self.paper_id),
            headers=headers or self.author_headers)
        return response.status_code, json.loads(response.data)

    def test_nothing_is_shared_before_a_decision(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, 'Clear and useful.')
        self.assertEqual(self._comments(), (200, []))

    def test_shared_answers_after_a_decision_without_names_or_scores(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, 'Clear and useful.')
        self._decide('ACCEPT_W_REVISION', self.paper_id)

        status, data = self._comments()
        self.assertEqual(status, 200)
        self.assertEqual(data[0]['version'], 1)
        review = data[0]['reviews'][0]
        self.assertEqual(review['reviewer'], 1)
        self.assertEqual(review['answers'][0]['display_value'], 'Clear and useful.')
        raw = json.dumps(data)
        self.assertNotIn('reviewer1@example.com', raw)
        self.assertNotIn('Rex', raw)
        self.assertNotIn('score', raw)

    def test_unshared_questions_stay_private(self):
        self.seed_static_data()
        self._share_comments(False)
        self._review('reviewer1@example.com', self.reviewer1_headers, 'Private note.')
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(self._comments(), (200, []))

    def test_only_decided_versions_are_shared(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, 'On version one.')
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._revise_paper('Second title')
        self._review('reviewer2@example.com', self.reviewer2_headers, 'On version two.')

        data = self._comments()[1]
        self.assertEqual([v['version'] for v in data], [1])
        self.assertEqual(data[0]['reviews'][0]['answers'][0]['display_value'], 'On version one.')

    def test_only_the_author_can_read_them(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, 'Clear and useful.')
        self._decide('REJECTED', self.paper_id)
        for headers in (self.admin_headers, self.reviewer1_headers):
            status, _ = self._comments(headers)
            self.assertEqual(status, 404)

    def test_validation(self):
        self.assertIsNone(validate_question_settings('long-text', None))
        self.assertIsNone(validate_question_settings('long-text', {'visible_to_applicant': True}))
        self.assertIsNotNone(validate_question_settings('long-text', {'visible_to_applicant': 'yes'}))
        self.assertIsNotNone(validate_question_settings('long-text', ['visible_to_applicant']))
        for score_type in ('numeric', 'radio'):
            self.assertIsNotNone(validate_question_settings(score_type, {'visible_to_applicant': True}))
        self.assertIsNotNone(validate_question_settings('short-text', {'weight': 2, 'visible_to_applicant': True}))

    def test_a_shared_score_question_is_never_returned(self):
        self.seed_static_data()
        question = db.session.query(FormQuestion).get(self.comments_id)
        question.type = 'numeric'
        question.settings = {'visible_to_applicant': True}
        db.session.commit()
        self._review('reviewer1@example.com', self.reviewer1_headers, '4')
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._comments(), (200, []))

    def test_a_decision_set_back_to_review_hides_the_reviews(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, 'Clear and useful.')
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._decide('REVIEW', self.paper_id)
        self.assertEqual(self._comments(), (200, []))

    def test_reviewer_numbers_count_every_submitted_review(self):
        self.seed_static_data()
        self._share_comments()
        self._review('reviewer1@example.com', self.reviewer1_headers, '')
        self._review('reviewer2@example.com', self.reviewer2_headers, 'Second reviewer.')
        self._decide('REJECTED', self.paper_id)
        reviews = self._comments()[1][0]['reviews']
        self.assertEqual([r['reviewer'] for r in reviews], [2])
