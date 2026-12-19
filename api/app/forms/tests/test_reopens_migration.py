"""The data change in migration a7c4e2d19b63 (lock_until_revision moved into
the decision options)."""
import importlib.util
import os
import unittest

_PATH = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'migrations', 'versions',
                     'a7c4e2d19b63_reopens_for_author.py')
_spec = importlib.util.spec_from_file_location('reopens_for_author', _PATH)
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)


def _option(status, **extra):
    return dict({'status': status, 'notify': True, 'final': False}, **extra)


class ReopensMigrationTest(unittest.TestCase):

    def test_a_form_without_the_lock_is_left_alone(self):
        self.assertIsNone(migration.moved({'decision_options': [_option('ACCEPTED')]}))

    def test_listed_decisions_reopen(self):
        settings = migration.moved({
            'lock_until_revision': ['ACCEPT_W_REVISION'],
            'decision_options': [_option('ACCEPTED'), _option('ACCEPT_W_REVISION')]})
        self.assertNotIn('lock_until_revision', settings)
        self.assertEqual([o['reopens_for_author'] for o in settings['decision_options']],
                         [False, True])

    def test_a_listed_decision_the_form_does_not_offer_keeps_the_form_locked(self):
        settings = migration.moved({
            'lock_until_revision': ['REJECT_W_ENCOURAGEMENT'],
            'decision_options': [_option('ACCEPTED')]})
        options = settings['decision_options']
        self.assertEqual([o['status'] for o in options], ['ACCEPTED', 'REJECT_W_ENCOURAGEMENT'])
        self.assertEqual(options[1], {'status': 'REJECT_W_ENCOURAGEMENT', 'notify': False,
                                      'final': False, 'reopens_for_author': True})
        self.assertTrue(any(o['reopens_for_author'] for o in options))

    def test_an_empty_list_means_no_lock(self):
        settings = migration.moved({'lock_until_revision': [],
                                    'decision_options': [_option('ACCEPTED')]})
        self.assertFalse(any(o['reopens_for_author'] for o in settings['decision_options']))
