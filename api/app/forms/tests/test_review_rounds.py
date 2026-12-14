"""Review rounds: reviews record the version they cover, and with the review
form's review_each_version setting on, each version gets its own round."""
import json

from app import db
from app.forms import settings_registry
from app.forms import system as form_system
from app.forms.decision_options import DECISIONS, option
from app.forms.models import (
    Form, FormTranslation, FormSection, FormQuestion, FormQuestionTranslation,
    FormResponse
)
from app.utils.testing import ApiTestCase


# Every decision is offered. Accepted and rejected end a paper's review, and
# the author is emailed by default when rejected or waitlisted.
DECISION_OPTIONS = [option(status, notify=status in ('REJECTED', 'WAITLIST'),
                           final=status in ('ACCEPTED', 'REJECTED'))
                    for status in DECISIONS]


class ReviewRoundsTestCase(ApiTestCase):
    """A journal-like event with one submitted paper at version 1."""

    REVIEW_EACH_VERSION = True

    def seed_static_data(self):
        # Ids are held as plain integers: ORM instances are detached once the
        # test issues requests, and re-reading attributes off them raises.
        event = self.add_event(key='ROUNDS2026', uses_new_forms=True)
        self.event_id = event.id
        admin = self.add_user('editor@example.com', 'Esi', 'Editor', password='pw')
        self.add_event_role('admin', admin.id, self.event_id)
        author = self.add_user('author@example.com', 'Ada', 'Author', password='pw')
        self.add_user('reviewer1@example.com', 'Rex', 'One', password='pw')
        self.add_user('reviewer2@example.com', 'Rae', 'Two', password='pw')
        self.add_email_template('reviews-assigned')
        self.add_email_template('application-submitted')

        paper_form = Form(event_id=self.event_id, created_by_user_id=admin.id,
                          form_type='application', multiple_responses=True, is_open=True,
                          settings={'decision_options': DECISION_OPTIONS})
        db.session.add(paper_form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=paper_form.id, language='en', name='Paper'))
        section = FormSection(form_id=paper_form.id, order=1)
        db.session.add(section)
        db.session.flush()
        title = FormQuestion(form_id=paper_form.id, section_id=section.id, order=1,
                             question_type='short-text', is_required=True, key='review-identifier')
        db.session.add(title)
        db.session.flush()
        db.session.add(FormQuestionTranslation(title.id, 'en', 'Title'))

        review_form = Form(event_id=self.event_id, created_by_user_id=admin.id,
                           form_type='review', stage=1, multiple_responses=True,
                           linked_form_id=paper_form.id, is_open=True,
                           settings={'num_reviews_required': 1,
                                     'review_each_version': self.REVIEW_EACH_VERSION})
        db.session.add(review_form)
        db.session.flush()
        db.session.add(FormTranslation(form_id=review_form.id, language='en', name='Review'))
        review_section = FormSection(form_id=review_form.id, order=1)
        db.session.add(review_section)
        db.session.flush()
        comments = FormQuestion(form_id=review_form.id, section_id=review_section.id, order=1,
                                question_type='long-text', is_required=False)
        db.session.add(comments)
        db.session.flush()
        db.session.add(FormQuestionTranslation(comments.id, 'en', 'Comments'))
        db.session.commit()

        self.paper_form_id = paper_form.id
        self.review_form_id = review_form.id
        self.title_id = title.id
        self.comments_id = comments.id
        self.author_id = author.id

        self.admin_headers = self.get_auth_header_for('editor@example.com', 'pw')
        self.author_headers = self.get_auth_header_for('author@example.com', 'pw')
        self.reviewer1_headers = self.get_auth_header_for('reviewer1@example.com', 'pw')
        self.reviewer2_headers = self.get_auth_header_for('reviewer2@example.com', 'pw')

        self.paper_id = self._submit_paper('First title')

    def _json(self, method, url, headers, body=None):
        # A JSON content type on a request without a body makes the argument
        # parser reject it.
        kwargs = {'headers': headers}
        if body is not None:
            kwargs.update(data=json.dumps(body), content_type='application/json')
        response = getattr(self.app, method)(url, **kwargs)
        return response.status_code, json.loads(response.data)

    def _submit_paper(self, title):
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'answers': [{'question_id': self.title_id, 'value': title}]})
        self.assertEqual(status, 201, data)
        paper_id = data['id']
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        return paper_id

    def _edit_paper(self, title):
        status, data = self._json(
            'put', '/api/v1/forms/{}/responses'.format(self.paper_form_id), self.author_headers,
            {'response_id': self.paper_id, 'answers': [{'question_id': self.title_id, 'value': title}]})
        self.assertEqual(status, 200, data)

    def _revise_paper(self, title):
        """Edit and resubmit, which stores the next version."""
        self._edit_paper(title)
        status, data = self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.paper_form_id, self.paper_id),
            self.author_headers)
        self.assertEqual(status, 200, data)
        return data['version']

    def _assign(self, email='reviewer1@example.com'):
        return self._json(
            'post',
            '/api/v1/forms/{}/responses/{}/reviews?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers, {'reviewer_email': email})

    def _bulk_assign(self, email='reviewer1@example.com', num_reviews=5):
        return self._json(
            'post',
            '/api/v1/forms/{}/review-assignments?event_id={}'.format(self.review_form_id, self.event_id),
            self.admin_headers,
            {'reviewer_user_email': email, 'num_reviews': num_reviews, 'event_id': self.event_id})

    def _reviews_of_paper(self):
        status, data = self._json(
            'get',
            '/api/v1/forms/{}/responses/{}/reviews?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers)
        self.assertEqual(status, 200, data)
        return data

    def _queue(self, headers):
        status, data = self._json(
            'get', '/api/v1/reviews/assigned?event_id={}'.format(self.event_id), headers)
        self.assertEqual(status, 200, data)
        return data

    def _review_detail(self, review_id, headers):
        status, data = self._json(
            'get', '/api/v1/reviews/assigned/{}?event_id={}'.format(review_id, self.event_id), headers)
        self.assertEqual(status, 200, data)
        return data

    def _submit_review(self, review_id, headers):
        return self._json(
            'post', '/api/v1/forms/{}/responses/{}/submit'.format(self.review_form_id, review_id), headers)

    def _unallocated(self):
        status, data = self._json(
            'get',
            '/api/v1/forms/{}/review-summary?event_id={}'.format(self.review_form_id, self.event_id),
            self.admin_headers)
        self.assertEqual(status, 200, data)
        return data['reviews_unallocated']

    def _dashboard_counts(self):
        status, data = self._json(
            'get',
            '/api/v1/forms/{}/review-dashboard?event_id={}'.format(self.review_form_id, self.event_id),
            self.admin_headers)
        self.assertEqual(status, 200, data)
        return data['counts']

    def _answer_values(self, detail):
        return [a['value'] for a in detail['application_response']['answers']]


class ReviewRoundsOnTest(ReviewRoundsTestCase):

    REVIEW_EACH_VERSION = True

    def test_assignment_records_the_version_it_covers(self):
        self.seed_static_data()

        status, data = self._assign()

        self.assertEqual(status, 201, data)
        review = db.session.query(FormResponse).get(data['review_response_id'])
        self.assertEqual(review.linked_response_version, 1)

    def test_reviewer_cannot_be_assigned_twice_to_the_same_version(self):
        self.seed_static_data()
        self._assign()

        status, data = self._assign()

        self.assertEqual(status, 400, data)

    def test_earlier_reviewer_can_be_assigned_again_to_a_new_version(self):
        self.seed_static_data()
        self._assign()
        self.assertEqual(self._revise_paper('Revised title'), 2)

        status, data = self._assign()

        self.assertEqual(status, 201, data)
        review = db.session.query(FormResponse).get(data['review_response_id'])
        self.assertEqual(review.linked_response_version, 2)

    def test_bulk_assignment_looks_only_at_the_current_version(self):
        self.seed_static_data()
        status, data = self._bulk_assign()
        self.assertEqual((status, data['reviews_assigned']), (201, 1))
        # The paper has its one required review, so nothing is left to assign.
        self.assertEqual(self._bulk_assign()[1]['reviews_assigned'], 0)
        self.assertEqual(self._unallocated(), 0)

        self._revise_paper('Revised title')

        self.assertEqual(self._unallocated(), 1)
        status, data = self._bulk_assign()
        self.assertEqual((status, data['reviews_assigned']), (201, 1))
        self.assertEqual(self._unallocated(), 0)

    def test_queue_and_counts_show_only_the_current_round(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        self._revise_paper('Revised title')
        second = self._assign()[1]['review_response_id']

        queue = self._queue(self.reviewer1_headers)

        self.assertEqual([a['review_response_id'] for a in queue['assignments']], [second])
        self.assertEqual(queue['counts']['total'], 1)
        self.assertNotEqual(first, second)
        counts = self._dashboard_counts()
        self.assertEqual(counts['reviews_assigned'], 1)
        self.assertEqual(counts['reviews_submitted'], 0)

    def test_reviewer_reads_the_version_they_were_assigned(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        # An edit that is saved but not resubmitted is not part of any version.
        self._edit_paper('Unsubmitted edit')
        detail = self._review_detail(first, self.reviewer1_headers)
        self.assertEqual(self._answer_values(detail), ['First title'])
        self.assertEqual(detail['identifiers'][0]['value'], 'First title')

        self._revise_paper('Revised title')
        second = self._assign()[1]['review_response_id']

        old = self._review_detail(first, self.reviewer1_headers)
        new = self._review_detail(second, self.reviewer1_headers)
        self.assertEqual(self._answer_values(old), ['First title'])
        self.assertEqual((old['application_version'], old['is_current_version']), (1, False))
        self.assertEqual(self._answer_values(new), ['Revised title'])
        self.assertEqual((new['application_version'], new['is_current_version']), (2, True))

    def test_review_of_an_older_version_can_still_be_submitted_as_history(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        self._revise_paper('Revised title')

        status, data = self._submit_review(first, self.reviewer1_headers)

        self.assertEqual(status, 200, data)
        review = db.session.query(FormResponse).get(first)
        self.assertTrue(review.is_submitted)
        self.assertEqual(review.linked_response_version, 1)
        # It does not count towards the current round.
        self.assertEqual(self._unallocated(), 1)
        self.assertEqual(self._dashboard_counts()['reviews_submitted'], 0)

    def test_admin_sees_earlier_reviews_as_history(self):
        self.seed_static_data()
        self._assign()
        self._revise_paper('Revised title')
        self._assign('reviewer2@example.com')

        reviews = self._reviews_of_paper()

        self.assertEqual([(r['response_version'], r['is_current_version']) for r in reviews],
                         [(1, False), (2, True)])

    def test_removing_a_reviewer_targets_the_current_round(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        self._submit_review(first, self.reviewer1_headers)
        self._revise_paper('Revised title')
        second = self._assign()[1]['review_response_id']
        reviewer_id = db.session.query(FormResponse).get(second).user_id

        status, data = self._json(
            'delete',
            '/api/v1/forms/{}/responses/{}/reviews?event_id={}'.format(
                self.paper_form_id, self.paper_id, self.event_id),
            self.admin_headers, {'reviewer_user_id': reviewer_id})

        self.assertEqual(status, 200, data)
        self.assertIsNotNone(db.session.query(FormResponse).get(first))
        self.assertIsNone(db.session.query(FormResponse).get(second))


class ReviewStagesAndRoundsTest(ReviewRoundsTestCase):
    """Stages are separate review forms, one of them active for the event;
    rounds are the versions of a paper. A new version starts a round in the
    stage that is active and leaves the stage where it is."""

    def seed_static_data(self):
        super().seed_static_data()
        creator_id = db.session.query(Form).get(self.paper_form_id).created_by_user_id
        second = Form(event_id=self.event_id, created_by_user_id=creator_id, form_type='review', stage=2,
                      multiple_responses=True, linked_form_id=self.paper_form_id, is_open=True,
                      settings={'num_reviews_required': 1, 'review_each_version': True})
        db.session.add(second)
        db.session.flush()
        db.session.add(FormTranslation(form_id=second.id, language='en', name='Second review'))
        db.session.add(FormSection(form_id=second.id, order=1))
        form_system.set_active_review_stage(self.event_id, 1)
        db.session.commit()
        self.second_review_form_id = second.id

    def _stage(self):
        db.session.expire_all()
        return form_system.get_active_review_form(self.event_id).stage

    def _reviews(self, review_form_id):
        db.session.expire_all()
        return [(r.linked_response_version, r.form_id) for r in
                db.session.query(FormResponse).filter_by(form_id=review_form_id).order_by(FormResponse.id)]

    def test_a_resubmission_stays_in_the_active_stage(self):
        self.seed_static_data()
        status, data = self._assign()
        self.assertEqual(status, 201, data)
        self.assertEqual(self._reviews(self.review_form_id), [(1, self.review_form_id)])

        form_system.set_active_review_stage(self.event_id, 2)
        db.session.commit()
        self.assertEqual(self._revise_paper('Second title'), 2)

        # The paper's new version doesn't send the event back to stage 1.
        self.assertEqual(self._stage(), 2)
        status, data = self._assign()
        self.assertEqual(status, 201, data)
        self.assertEqual(self._reviews(self.second_review_form_id), [(2, self.second_review_form_id)])
        # The first stage's review still covers the version it was written for.
        self.assertEqual(self._reviews(self.review_form_id), [(1, self.review_form_id)])

        # The paper's reviewers are those of the active stage, on its current version.
        listed = self._reviews_of_paper()
        self.assertEqual([(r['response_version'], r['is_current_version']) for r in listed], [(2, True)])

    def test_each_stage_has_its_own_rounds(self):
        self.seed_static_data()
        self._assign()
        self._revise_paper('Second title')
        # Stage 1 is still active: the same reviewer gets a second round there.
        status, data = self._assign()
        self.assertEqual(status, 201, data)
        self.assertEqual([version for version, _ in self._reviews(self.review_form_id)], [1, 2])
        self.assertEqual(self._reviews(self.second_review_form_id), [])


class ReviewRoundsOffTest(ReviewRoundsTestCase):
    """Without the setting, a new version changes nothing about reviewing."""

    REVIEW_EACH_VERSION = False

    def test_assignment_still_records_the_version(self):
        self.seed_static_data()

        status, data = self._assign()

        self.assertEqual(status, 201, data)
        review = db.session.query(FormResponse).get(data['review_response_id'])
        self.assertEqual(review.linked_response_version, 1)

    def test_reviewer_stays_assigned_across_versions(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        self._revise_paper('Revised title')

        status, data = self._assign()

        self.assertEqual(status, 400, data)
        self.assertEqual(self._bulk_assign()[1]['reviews_assigned'], 0)
        self.assertEqual(self._unallocated(), 0)
        queue = self._queue(self.reviewer1_headers)
        self.assertEqual([a['review_response_id'] for a in queue['assignments']], [first])
        self.assertEqual(self._dashboard_counts()['reviews_assigned'], 1)

    def test_reviewer_reads_the_live_answers(self):
        self.seed_static_data()
        first = self._assign()[1]['review_response_id']
        self._edit_paper('Unsubmitted edit')

        detail = self._review_detail(first, self.reviewer1_headers)

        self.assertEqual(self._answer_values(detail), ['Unsubmitted edit'])
        self.assertIsNone(detail['application_version'])
        reviews = self._reviews_of_paper()
        self.assertEqual([(r['response_version'], r['is_current_version']) for r in reviews],
                         [(None, True)])


class ReviewEachVersionSettingTest(ApiTestCase):

    def test_setting_must_be_a_boolean(self):
        validate = settings_registry.validate_form_settings
        self.assertIsNone(validate({'review_each_version': True}, 'review'))
        self.assertIsNone(validate({'review_each_version': False}, 'review'))
        self.assertIsNone(validate({}, 'review'))
        self.assertIsNotNone(validate({'review_each_version': 'yes'}, 'review'))

    def test_setting_is_off_by_default(self):
        self.assertFalse(settings_registry.creation_defaults('review')['review_each_version'])
