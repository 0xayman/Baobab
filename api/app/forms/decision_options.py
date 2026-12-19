"""The decision_options form setting: the decisions the editors of an
application form can record on a response, each with what recording it does.

    [{"status": "ACCEPT_W_REVISION", "notify": true, "final": false,
      "reopens_for_author": true,
      "label": {"en": "Minor revision", "fr": "Révision mineure"}}, ...]

`status` is an outcome status name. `label`, optional, names the decision in
each of the event's languages; without it the decision's default name is used. `notify` says whether the applicant is
emailed unless the editor chooses otherwise. `final` says whether the decision
ends the response's review, so that it leaves the review queues and counts.
`reopens_for_author` says whether the decision lets the author edit and
resubmit; when any option reopens, the form's submitted responses are locked
until one that reopens is made on them (see revision_lock).

A form offers exactly the decisions it lists; a form without the setting
offers none.
"""
import re

from app.outcome.models import Status

SETTING = 'decision_options'

# Every outcome status but REVIEW ("in review"), which is the state before a
# decision, not a decision. The order, from accepting to turning down, is the
# order the form editor lists them in.
DECISIONS = ['ACCEPTED', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REJECTED', 'WAITLIST']
assert set(DECISIONS) == set(Status.__members__) - {Status.REVIEW.name}

_FLAGS = ('notify', 'final', 'reopens_for_author')
LABEL = 'label'
MAX_LABEL_LENGTH = 100
# A language code as events store them: "en", "fr", "pt-BR".
LANGUAGE_CODE = re.compile(r'^[a-z]{2,3}(-[A-Za-z]{2,4})?$')


def option(status, notify=False, final=False, label=None, reopens_for_author=False):
    entry = {'status': status, 'notify': notify, 'final': final, 'reopens_for_author': reopens_for_author}
    if label:
        entry[LABEL] = dict(label)
    return entry


def _label_error(label):
    if label is None:
        return None
    if not isinstance(label, dict) or not all(
            isinstance(language, str) and LANGUAGE_CODE.match(language)
            and isinstance(text, str) and text.strip() and len(text) <= MAX_LABEL_LENGTH
            for language, text in label.items()):
        return ('label must map each language code (such as en) to a name of 1 to {} '
                'characters'.format(MAX_LABEL_LENGTH))
    return None


def _option_error(entry):
    if not isinstance(entry, dict) or entry.get('status') not in DECISIONS:
        return 'each needs a status from: {}'.format(', '.join(DECISIONS))
    if set(entry) - {'status', LABEL, *_FLAGS}:
        return 'each may only have status, {} and {}'.format(', '.join(_FLAGS), LABEL)
    for flag in _FLAGS:
        if not isinstance(entry.get(flag, False), bool):
            return '{} must be true or false'.format(flag)
    return _label_error(entry.get(LABEL))


def validate_decision_options(settings):
    """An error message if decision_options in `settings` is malformed, else None."""
    if not isinstance(settings, dict):
        return None
    options = settings.get(SETTING)
    if options is None:
        return None
    if not isinstance(options, list):
        return 'settings.{} must be a list of decisions'.format(SETTING)
    for entry in options:
        error = _option_error(entry)
        if error:
            return 'settings.{}: {}'.format(SETTING, error)
    statuses = [entry['status'] for entry in options]
    if len(set(statuses)) != len(statuses):
        return 'settings.{} lists a decision more than once'.format(SETTING)
    return None


def decision_options(form):
    """The decisions `form` offers, in the order it lists them."""
    return [option(entry['status'], bool(entry.get('notify')), bool(entry.get('final')),
                   {k: v.strip() for k, v in (entry.get(LABEL) or {}).items()},
                   bool(entry.get('reopens_for_author')))
            for entry in (form.settings or {}).get(SETTING) or []]


def decision_option(form, status_name):
    """The form's option for `status_name`, or None when it doesn't offer it."""
    return next((entry for entry in decision_options(form) if entry['status'] == status_name), None)


def reopening_statuses(form):
    """The names of the decisions that reopen `form`'s responses for their authors."""
    return {entry['status'] for entry in decision_options(form) if entry['reopens_for_author']}


def final_statuses(form):
    """The names of the decisions that end the review of `form`'s responses."""
    return {entry['status'] for entry in decision_options(form) if entry['final']}


def option_label(form, status_name, language=None):
    """The name `form` gives the decision `status_name` in `language`. None
    when it gives none in that language, so the default name (which is
    translated) applies rather than a name in another language."""
    entry = decision_option(form, status_name) if form is not None else None
    labels = (entry or {}).get(LABEL) or {}
    name = labels.get(language or 'en')
    return name.strip() if name else None
