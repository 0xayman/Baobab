import { useEffect, useState } from 'react';
import i18n from 'i18next';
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

// The name a decision option gives itself in `language` (or in any language
// it has), else the decision's default name, translated with `t`.
export function decisionOptionLabel(option, status, t, language = i18n.language) {
  const labels = (option && option.label) || {};
  const own = labels[(language || '').slice(0, 2)] || labels[language] || Object.values(labels)[0];
  return own || t(DECISION_LABELS[status] || status);
}

// The option `form` offers for `status`, if any.
export function formDecisionOption(form, status) {
  const options = (form && form.settings && form.settings.decision_options) || [];
  return options.find(option => option.status === status);
}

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
