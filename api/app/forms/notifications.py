"""Staff emails on submission: a form's notify_roles_on_submit setting names the
event roles whose members are emailed whenever someone submits a response to
it. Empty or missing means nobody is emailed."""
from app import db
from app.events.models import EventRole
from app.users.models import AppUser

SETTING = 'notify_roles_on_submit'

# Every event role the system checks for.
EVENT_ROLES = (
    'admin', 'reviewer', 'submissions-editor', 'form-viewer', 'registration-admin',
    'registration-volunteer', 'treasurer', 'programme-editor', 'comms-officer',
)


def validate_notify_roles(settings):
    """An error message if notify_roles_on_submit in `settings` is malformed, else None."""
    if not isinstance(settings, dict):
        return None
    roles = settings.get(SETTING)
    if roles is None:
        return None
    if not isinstance(roles, list) or not all(isinstance(r, str) and r in EVENT_ROLES for r in roles):
        return 'settings.{} must be a list of event roles, from: {}'.format(SETTING, ', '.join(EVENT_ROLES))
    return None


def roles_to_notify(form):
    return list((form.settings or {}).get(SETTING) or [])


def staff_to_notify(form, exclude_user_id=None):
    """The active users holding one of the form's notify roles in its event,
    each once, leaving out `exclude_user_id` (the person who submitted)."""
    roles = roles_to_notify(form)
    if not roles:
        return []
    query = (db.session.query(AppUser)
             .join(EventRole, EventRole.user_id == AppUser.id)
             .filter(EventRole.event_id == form.event_id,
                     EventRole.role.in_(roles),
                     AppUser.active == True,  # noqa: E712
                     AppUser.is_deleted == False)  # noqa: E712
             .distinct()
             .order_by(AppUser.id))
    if exclude_user_id is not None:
        query = query.filter(AppUser.id != exclude_user_id)
    return query.all()
