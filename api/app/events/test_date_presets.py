"""Which dates an event of each type has (app/events/date_presets.py)."""
from datetime import datetime, timedelta
import unittest

from app.events import date_presets
from app.events.models import EventType
from app.events.repository import EventRepository
from app.utils.testing import ApiTestCase


class DatePresetsTest(unittest.TestCase):

    def test_an_open_ended_type_requires_and_keeps_only_its_own_dates(self):
        self.assertTrue(date_presets.is_open_ended(EventType.JOURNAL))
        self.assertEqual(date_presets.required_dates('journal'), ('start_date',))
        stored = date_presets.stored_dates(EventType.JOURNAL, {
            field: datetime(2099, 12, 31) for field in date_presets.ALL_DATE_FIELDS})
        self.assertEqual(stored['start_date'], datetime(2099, 12, 31))
        self.assertTrue(all(stored[f] is None for f in date_presets.ALL_DATE_FIELDS if f != 'start_date'))

    def test_other_types_keep_every_date(self):
        for event_type in (EventType.EVENT, EventType.PROGRAMME, EventType.AWARD, EventType.CALL):
            self.assertFalse(date_presets.is_open_ended(event_type))
            self.assertEqual(date_presets.required_dates(event_type), date_presets.ALL_DATE_FIELDS)
            dates = {field: datetime(2030, 1, 1) for field in date_presets.ALL_DATE_FIELDS}
            self.assertEqual(date_presets.stored_dates(event_type, dates), dates)

    def test_every_event_type_has_a_preset(self):
        self.assertEqual(set(date_presets.PRESETS), set(EventType.__members__))


class DatePresetsApiTest(ApiTestCase):

    def test_the_settings_page_reads_the_presets(self):
        self.assertEqual(self.app.get('/api/v1/event-date-presets').status_code, 401)
        self.add_user('reader@example.com')
        response = self.app.get('/api/v1/event-date-presets',
                                headers=self.get_auth_header_for('reader@example.com'))
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertEqual(data['JOURNAL'], {'phases': [['start_date']], 'open_ended': True,
                                           'names': {'start_date': 'Journal Start Date'}})
        self.assertEqual(data['CALL']['phases'][0], ['application_open', 'application_close'])

    def test_an_event_with_no_end_date_is_upcoming(self):
        org = self.add_organisation()
        past = datetime.now() - timedelta(days=30)
        journal = self.add_event(key='journal', event_type=EventType.JOURNAL, start_date=past, end_date=past,
                                 organisation_id=org.id)
        self.add_event(key='ended', start_date=past, end_date=past, organisation_id=org.id)
        self.assertIsNone(journal.end_date)
        upcoming = {e.key for e in EventRepository.get_upcoming_for_organisation(org.id)}
        self.assertIn('journal', upcoming)
        self.assertNotIn('ended', upcoming)
