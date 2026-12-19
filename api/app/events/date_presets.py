"""Which dates an event of each type has.

Event type is a preset, not a switch: this table says, for each type, which
dates its events have (grouped as an open and close pair, or a single date),
whether it is open-ended (no end date, and no dates beyond its own), and any
name that differs from the usual one. Event create and update, the Event model,
the upcoming-events query and the event settings page read it; no code asks
whether an event is a journal to decide its dates.

A type that isn't open-ended still stores every date: the settings page fills
the ones it doesn't use with a far-future date. An open-ended type stores only
its own dates; the others are left empty.
"""
APPLICATION = ('application_open', 'application_close')
REVIEW = ('review_open', 'review_close')
SELECTION = ('selection_open', 'selection_close')
OFFER = ('offer_open', 'offer_close')
REGISTRATION = ('registration_open', 'registration_close')
EVENT_DATES = ('start_date', 'end_date')

ALL_PHASES = (APPLICATION, REVIEW, SELECTION, OFFER, REGISTRATION, EVENT_DATES)
ALL_DATE_FIELDS = tuple(field for phase in ALL_PHASES for field in phase)

# By EventType name.
PRESETS = {
    'EVENT': {'phases': ALL_PHASES},
    'PROGRAMME': {'phases': ALL_PHASES},
    'AWARD': {'phases': (APPLICATION, REVIEW, SELECTION, OFFER)},
    'CALL': {'phases': (APPLICATION, REVIEW, SELECTION)},
    # A journal is open from its start date with no end.
    'JOURNAL': {'phases': (('start_date',),), 'open_ended': True,
                'names': {'start_date': 'Journal Start Date'}},
}


def _name(event_type):
    """The EventType name of `event_type`, given as an EventType or a string."""
    return getattr(event_type, 'name', None) or str(event_type).upper()


def preset(event_type):
    return PRESETS.get(_name(event_type), PRESETS['EVENT'])


def is_open_ended(event_type):
    return bool(preset(event_type).get('open_ended'))


def own_dates(event_type):
    return tuple(field for phase in preset(event_type)['phases'] for field in phase)


def required_dates(event_type):
    """The dates an event of `event_type` must be given when created or updated."""
    return own_dates(event_type) if is_open_ended(event_type) else ALL_DATE_FIELDS


def stored_dates(event_type, dates):
    """`dates` ({field: value}) as an event of `event_type` stores them: an
    open-ended type keeps only its own dates."""
    if not is_open_ended(event_type):
        return {field: dates.get(field) for field in ALL_DATE_FIELDS}
    own = own_dates(event_type)
    return {field: dates.get(field) if field in own else None for field in ALL_DATE_FIELDS}


def describe():
    """The presets as the event settings page reads them."""
    return {
        name: {
            'phases': [list(phase) for phase in entry['phases']],
            'open_ended': bool(entry.get('open_ended')),
            'names': dict(entry.get('names') or {}),
        }
        for name, entry in PRESETS.items()
    }
