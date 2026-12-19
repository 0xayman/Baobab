"""The decision_options form setting and changing a paper's decision."""
from app import db
from app.forms.decision_options import (decision_options, final_statuses, option, option_label,
                                        validate_decision_options)
from app.forms.models import Form
from app.forms.tests.test_paper_decisions import PaperDecisionTestCase
from app.outcome.models import Outcome
from app.outbox.models import OutboxMessage


class DecisionOptionsTest(PaperDecisionTestCase):

    def _set_options(self, options):
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = dict(form.settings or {}, decision_options=options)
        db.session.commit()

    def test_validation(self):
        def error(options):
            return validate_decision_options({'decision_options': options})

        self.assertIsNone(validate_decision_options({}))
        self.assertIsNone(error([]))
        self.assertIsNone(error([{'status': 'ACCEPTED'}]))
        self.assertIsNone(error([option('ACCEPTED', final=True), option('ACCEPT_W_REVISION', notify=True)]))
        self.assertIsNotNone(error('ACCEPTED'))
        self.assertIsNotNone(error(['ACCEPTED']))
        self.assertIsNotNone(error([{'status': 'MAYBE'}]))
        self.assertIsNotNone(error([{'status': 'REVIEW'}]))
        self.assertIsNotNone(error([{'notify': True}]))
        self.assertIsNotNone(error([{'status': 'ACCEPTED', 'notify': 'yes'}]))
        self.assertIsNotNone(error([{'status': 'ACCEPTED', 'final': 1}]))
        self.assertIsNotNone(error([{'status': 'ACCEPTED', 'colour': 'green'}]))
        self.assertIsNotNone(error([option('ACCEPTED'), option('ACCEPTED', final=True)]))

    def test_options_read_back_complete_and_in_order(self):
        self.seed_static_data()
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = {'decision_options': [{'status': 'REJECTED', 'final': True}, {'status': 'ACCEPTED'}]}
        self.assertEqual(decision_options(form), [option('REJECTED', final=True), option('ACCEPTED')])
        self.assertEqual(final_statuses(form), {'REJECTED'})
        form.settings = None
        self.assertEqual(decision_options(form), [])

    def test_form_update_rejects_unknown_decisions(self):
        self.seed_static_data()
        url = '/api/v1/forms/{}'.format(self.paper_form_id)
        status, _ = self._json('put', url, self.admin_headers,
                               {'settings': {'decision_options': [option('MAYBE')]}})
        self.assertEqual(status, 400)
        status, data = self._json('put', url, self.admin_headers,
                                  {'settings': {'decision_options': [option('ACCEPTED'), option('REJECTED')]}})
        self.assertEqual(status, 200, data)

    def test_only_offered_decisions_can_be_recorded_on_a_paper(self):
        self.seed_static_data()
        self._set_options([option('ACCEPTED'), option('REJECTED')])
        self.assertEqual(self._decide('WAITLIST', self.paper_id), 400)
        self.assertEqual(self._decide('ACCEPTED', self.paper_id), 201)

    def test_a_form_without_options_offers_no_decision(self):
        self.seed_static_data()
        for options in ([], None):
            self._set_options(options)
            self.assertEqual(self._decide('ACCEPTED', self.paper_id), 400)
        self.assertEqual(db.session.query(Outcome).count(), 0)

    def test_a_decision_on_the_person_is_not_held_to_the_options(self):
        self.seed_static_data()
        self._set_options([option('ACCEPTED')])
        self.assertEqual(self._decide('WAITLIST'), 201)

    def test_in_review_cannot_be_recorded(self):
        self.seed_static_data()
        self.assertEqual(self._decide('REVIEW', self.paper_id), 400)
        self.assertEqual(self._decide('REVIEW'), 400)

    def test_the_option_says_whether_the_author_is_emailed(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._set_options([option('REJECTED', notify=False), option('ACCEPT_W_REVISION', notify=True)])
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 0)
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertEqual(db.session.query(OutboxMessage).filter(
            OutboxMessage.recipient == 'author@example.com',
            OutboxMessage.subject.like('Your submission%')).count(), 1)

    def test_changing_a_decision_adds_an_outcome(self):
        self.seed_static_data()
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self._decide('ACCEPTED', self.paper_id)
        outcomes = db.session.query(Outcome).order_by(Outcome.id).all()
        self.assertEqual([o.status.name for o in outcomes], ['ACCEPT_W_REVISION', 'ACCEPTED'])
        self.assertEqual([o.latest for o in outcomes], [False, True])
        self.assertEqual(self._decision(self.paper_id)[1]['status'], 'ACCEPTED')

    def test_form_create_rejects_unknown_decisions(self):
        self.seed_static_data()
        status, _ = self._json('post', '/api/v1/forms?event_id={}'.format(self.event_id), self.admin_headers,
                               {'name': {'en': 'Papers'}, 'settings': {'decision_options': [option('REVIEW')]}})
        self.assertEqual(status, 400)

    def test_rerecording_the_same_rejection_sends_one_email(self):
        self.seed_static_data()
        self.add_email_template('outcome-rejected', subject='rejected')
        self._decide('REJECTED', self.paper_id)
        self._decide('REJECTED', self.paper_id)
        self.assertEqual(db.session.query(OutboxMessage).filter_by(subject='rejected').count(), 1)

    def test_changing_an_acceptance_back_to_a_revision_reopens_review(self):
        self.seed_static_data()
        self._decide('ACCEPTED', self.paper_id)
        self.assertEqual(self._unallocated(), 0)
        self._decide('ACCEPT_W_REVISION', self.paper_id)
        self.assertEqual(self._unallocated(), 1)


class DecisionLabelTest(PaperDecisionTestCase):
    """A decision option may name itself in each language; authors see that name."""

    LABEL = {'en': 'Minor revision', 'fr': 'Révision mineure'}

    def _name_revision(self):
        form = db.session.query(Form).get(self.paper_form_id)
        form.settings = dict(form.settings or {}, decision_options=[
            option('ACCEPTED', final=True), option('ACCEPT_W_REVISION', notify=True, label=self.LABEL)])
        db.session.commit()

    def test_validation(self):
        def error(label):
            return validate_decision_options({'decision_options': [
                {'status': 'ACCEPTED', 'label': label}]})

        self.assertIsNone(error(self.LABEL))
        self.assertIsNone(error({}))
        self.assertIsNotNone(error('Minor revision'))
        self.assertIsNotNone(error({'en': ''}))
        self.assertIsNotNone(error({'en': '   '}))
        self.assertIsNotNone(error({'en': 5}))
        self.assertIsNotNone(error({'en': 'x' * 101}))
        self.assertIsNotNone(error({'en ': 'Minor revision'}))
        self.assertIsNotNone(error({'english': 'Minor revision'}))
        self.assertIsNotNone(error({'en': 'x' * 50 + ' ' * 60}))
        self.assertIsNone(error({'pt-BR': 'Revisão menor'}))

    def test_label_in_the_readers_language_only(self):
        self.seed_static_data()
        self._name_revision()
        form = db.session.query(Form).get(self.paper_form_id)
        self.assertEqual(option_label(form, 'ACCEPT_W_REVISION', 'fr'), 'Révision mineure')
        # No name in Portuguese: the default (translated) name applies.
        self.assertIsNone(option_label(form, 'ACCEPT_W_REVISION', 'pt'))
        self.assertIsNone(option_label(form, 'ACCEPTED', 'en'))
        self.assertIsNone(option_label(form, 'REJECTED', 'en'))
        self.assertIsNone(option_label(None, 'ACCEPTED', 'en'))

    def test_author_list_and_event_card_carry_the_label(self):
        self.seed_static_data()
        self._name_revision()
        self.assertEqual(self._decide('ACCEPT_W_REVISION', self.paper_id), 201)

        status, data = self._json('get', '/api/v1/forms/{}/responses?language=fr'.format(self.paper_form_id),
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        paper = next(r for r in data['responses'] if r['id'] == self.paper_id)
        self.assertEqual(paper['decision']['label'], 'Révision mineure')

        status, data = self._json('get', '/api/v1/event-by-key?event_key=ROUNDS2026&language=en',
                                  self.author_headers)
        self.assertEqual(status, 200, data)
        self.assertEqual(data['status']['outcome_status'], 'ACCEPT_W_REVISION')
        self.assertEqual(data['status']['outcome_label'], 'Minor revision')
