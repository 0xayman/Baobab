import { useEffect, useState } from 'react';
import { formServices } from '../services/form/form.service';

// Wording for each decision and event role. Which decisions and roles exist
// comes from the server (GET /api/v1/form-settings); these are only labels,
// and are translation keys.
export const DECISION_LABELS = {
  ACCEPTED: 'Accept',
  ACCEPT_W_REVISION: 'Accept with Minor Revision',
  REJECT_W_ENCOURAGEMENT: 'Reject with Encouragement to Resubmit',
  REJECTED: 'Reject',
  WAITLIST: 'Waitlist',
};

const ROLE_LABELS = {
  'admin': 'Event Admin',
  'review-manager': 'Review Manager',
  'reviewer': 'Reviewer',
  'form-viewer': 'Form Response Viewer',
  'registration-admin': 'Registration Admin',
  'registration-volunteer': 'Registration Volunteer',
  'treasurer': 'Event Treasurer',
  'programme-editor': 'Programme Editor',
  'comms-officer': 'Comms Officer',
};

// One request per page load, shared by every component that asks.
let pending = null;

function loadRegistry() {
  if (!pending) {
    pending = formServices.getSettingsRegistry().then(({ registry }) => {
      if (!registry) pending = null;
      return registry;
    });
  }
  return pending;
}

const NOT_LOADED = {
  loaded: false,
  decisions: [],
  eventRoles: [],
  appliesTo: () => false,
};

// The decisions, event roles and form-setting scopes the server accepts.
// Until they arrive there are none, so nothing is offered that the server
// might refuse.
export function useFormSettingsRegistry() {
  const [registry, setRegistry] = useState(null);

  useEffect(() => {
    let mounted = true;
    loadRegistry().then((loaded) => {
      if (mounted && loaded) setRegistry(loaded);
    });
    return () => { mounted = false; };
  }, []);

  if (!registry) return NOT_LOADED;
  return {
    loaded: true,
    decisions: registry.decisions.map(value => ({ value, label: DECISION_LABELS[value] || value })),
    eventRoles: registry.event_roles.map(role => ({ role, label: ROLE_LABELS[role] || role })),
    // A setting registered for every form type has null for its types.
    appliesTo: (key, formType) => {
      const formTypes = registry.form_settings[key];
      return formTypes === null || (Array.isArray(formTypes) && formTypes.includes(formType));
    },
  };
}
