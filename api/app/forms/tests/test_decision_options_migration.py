"""The data change in migration c6e1f48a2d90 (decision options on every
application form), up and down."""
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'migrations', 'versions',
                     'c6e1f48a2d90_decision_options_for_every_application_form.py')
_spec = importlib.util.spec_from_file_location('decision_options_migration', _PATH)
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

JOURNAL = ['ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED']


def _round_trip(settings, event_type):
    down = migration.downgraded(settings, event_type)
    return migration.upgraded(down, event_type)


class DecisionOptionsMigrationTest(unittest.TestCase):

    def test_a_form_with_no_setting_gets_its_event_types_decisions(self):
        settings = migration.upgraded({}, 'EVENT')
        self.assertEqual(settings['decision_options'], [
            {'status': 'REJECTED', 'notify': True, 'final': True},
            {'status': 'WAITLIST', 'notify': True, 'final': False}])

    def test_a_journal_emailing_every_decision_keeps_its_emails_after_a_round_trip(self):
        settings = migration.upgraded({'decision_options': JOURNAL}, 'JOURNAL')
        self.assertTrue(all(o['notify'] for o in settings['decision_options']))
        self.assertEqual(_round_trip(settings, 'JOURNAL'), settings)

    def test_default_options_round_trip(self):
        settings = migration.upgraded({}, 'JOURNAL')
        self.assertEqual(migration.downgraded(settings, 'JOURNAL'), {})
        self.assertEqual(_round_trip(settings, 'JOURNAL'), settings)

    def test_options_already_stored_are_left_alone(self):
        stored = {'decision_options': [{'status': 'ACCEPTED', 'notify': False, 'final': True}]}
        self.assertIsNone(migration.upgraded(stored, 'CALL'))
