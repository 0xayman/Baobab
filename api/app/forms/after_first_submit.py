"""The after_first_submit question setting: the question is hidden, and so not
required, until its response has been submitted once. JAISD uses it for the
letter to reviewers and the final-file upload."""

SETTING = 'after_first_submit'


def validate_question_settings(settings):
    """An error message if after_first_submit in a question's `settings` is
    malformed, else None."""
    if not isinstance(settings, dict) or settings.get(SETTING) is None:
        return None
    if not isinstance(settings[SETTING], bool):
        return 'settings.{} must be true or false'.format(SETTING)
    return None


def hidden_before_first_submit(question, response):
    """Whether `question` is hidden from `response` because the response has
    never been submitted."""
    settings = question.settings if isinstance(question.settings, dict) else {}
    return bool(settings.get(SETTING)) and not response.version
