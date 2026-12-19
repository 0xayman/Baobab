"""Every setting a form or a question understands, registered once.

A form setting names the form types it applies to, how it is validated and
the value a new form of each type starts with. A question setting names how it
is validated. Validation and creation defaults both read this registry, so
they can't drift apart.

Event type is a preset, not a switch: EVENT_TYPE_PRESETS gives the settings a
new form starts with in an event of each type, and is read once, when the form
is created. Running code reads the stored setting and never the event type.
"""
from copy import deepcopy

from app import db
from app.events.models import Event, EventType
from app.forms import new_file_each_version, shared_reviews
from app.forms import notifications
from app.forms.decision_options import DECISIONS, SETTING as DECISION_OPTIONS, option, validate_decision_options
from app.forms.linked_display import LINKED_DISPLAY_KEY, validate_linked_display
from app.forms.system import APPLICATION, REVIEW

ALL_FORM_TYPES = None


class FormSetting:
    """One key of Form.settings.

    `form_types` are the form types the setting applies to (ALL_FORM_TYPES for
    every form, typed or not). `validate` takes the whole settings dict and
    returns an error message or None. `defaults` maps a form type to the value
    a new form of that type starts with, which is also how a form of that type
    behaves if it never stored the key; a type left out starts without the key.
    """

    def __init__(self, key, form_types=ALL_FORM_TYPES, validate=None, defaults=None):
        self.key = key
        self.form_types = form_types
        self.validate = validate
        self.defaults = defaults or {}

    def applies_to(self, form_type):
        return self.form_types is ALL_FORM_TYPES or form_type in self.form_types


def _validate_num_reviews_required(settings):
    value = settings.get('num_reviews_required')
    # bool is a subclass of int, so it has to be excluded explicitly.
    if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 1):
        return 'settings.num_reviews_required must be a whole number of at least 1'
    return None


def _validate_review_each_version(settings):
    value = settings.get('review_each_version')
    if value is not None and not isinstance(value, bool):
        return 'settings.review_each_version must be true or false'
    return None


FORM_SETTINGS = (
    FormSetting('page_per_section', defaults={APPLICATION: True, REVIEW: False}),
    FormSetting(LINKED_DISPLAY_KEY, validate=validate_linked_display),
    FormSetting(notifications.SETTING, validate=notifications.validate_notify_roles),
    FormSetting('num_reviews_required', (REVIEW,), _validate_num_reviews_required,
                defaults={REVIEW: 3}),
    FormSetting('num_optional_reviews', (REVIEW,), defaults={REVIEW: 0}),
    FormSetting('drop_optional_question_id', (REVIEW,), defaults={REVIEW: None}),
    FormSetting('drop_optional_agreement_values', (REVIEW,), defaults={REVIEW: None}),
    FormSetting('review_each_version', (REVIEW,), _validate_review_each_version,
                defaults={REVIEW: False}),
    FormSetting(DECISION_OPTIONS, (APPLICATION,), validate_decision_options),
)

_FORM_SETTINGS_BY_KEY = {setting.key: setting for setting in FORM_SETTINGS}

# The settings a new form starts with, by the type of its event and then by
# form type. They are laid over the registered defaults.
EVENT_TYPE_PRESETS = {
    EventType.JOURNAL: {
        APPLICATION: {
            notifications.SETTING: ['admin'],
            DECISION_OPTIONS: [
                # A submitted paper is locked until a revision is asked for
                # or it is accepted (when the final files are uploaded).
                option('ACCEPTED', notify=True, final=True, reopens_for_author=True),
                option('ACCEPT_W_REVISION', notify=True, reopens_for_author=True),
                option('REJECT_W_ENCOURAGEMENT', notify=True, reopens_for_author=True),
                option('REJECTED', notify=True, final=True),
            ],
        },
    },
    EventType.CALL: {
        APPLICATION: {
            DECISION_OPTIONS: [
                # An accepted applicant hears through their offer.
                option('ACCEPTED', final=True),
                option('REJECTED', notify=True, final=True),
            ],
        },
    },
    EventType.EVENT: {
        APPLICATION: {
            DECISION_OPTIONS: [
                option('REJECTED', notify=True, final=True),
                option('WAITLIST', notify=True),
            ],
        },
    },
}

# Each takes (question_type, settings) and returns an error message or None.
QUESTION_SETTING_VALIDATORS = (
    shared_reviews.validate_question_settings,
    lambda question_type, settings: new_file_each_version.validate_question_settings(settings),
)


def describe():
    """What the form editor offers, so it never keeps its own copy: the
    decisions a form can list, the event roles a form can notify, and the form
    types each form setting applies to (None for every form)."""
    return {
        'decisions': list(DECISIONS),
        'event_roles': list(notifications.EVENT_ROLES),
        'form_settings': {
            setting.key: None if setting.form_types is ALL_FORM_TYPES else list(setting.form_types)
            for setting in FORM_SETTINGS
        },
    }


def validate_form_settings(settings, form_type=None):
    """An error message if form `settings` are malformed or hold a setting
    that doesn't apply to forms of `form_type`, else None. Keys that aren't
    registered are left alone."""
    if not isinstance(settings, dict):
        return None
    for setting in FORM_SETTINGS:
        if settings.get(setting.key) is None:
            continue
        if not setting.applies_to(form_type):
            return 'settings.{} only applies to {} forms'.format(
                setting.key, ' and '.join(setting.form_types))
        error = setting.validate(settings) if setting.validate else None
        if error:
            return error
    return None


def validate_question_settings(question_type, settings):
    """An error message if a question's `settings` are malformed, else None."""
    for validate in QUESTION_SETTING_VALIDATORS:
        error = validate(question_type, settings)
        if error:
            return error
    return None


def creation_defaults(form_type, event_type=None):
    """The settings a new form of `form_type` starts with in an event of
    `event_type`: the registered defaults, with the event type's preset laid
    over them."""
    defaults = {setting.key: setting.defaults[form_type]
                for setting in FORM_SETTINGS if form_type in setting.defaults}
    preset = EVENT_TYPE_PRESETS.get(event_type, {}).get(form_type, {})
    defaults.update(deepcopy(preset))
    return defaults


def apply_creation_defaults(form, form_type):
    """Give a form of `form_type` that is being created its starting settings.
    A key the caller already set is kept."""
    event = db.session.query(Event).get(form.event_id) if form.event_id else None
    defaults = creation_defaults(form_type, event.event_type if event else None)
    if not defaults:
        return
    settings = dict(form.settings or {})
    for key, value in defaults.items():
        settings.setdefault(key, value)
    form.settings = settings


def form_setting(form, key):
    """A form's setting, falling back to the registered default for its form
    type when the form never stored it."""
    value = (form.settings or {}).get(key)
    return _FORM_SETTINGS_BY_KEY[key].defaults.get(form.form_type) if value is None else value
