import React, { useState, useEffect } from 'react';
import VisibilityExpressionEditor from './VisibilityExpressionEditor';
import { formServices } from '../../../services/form/form.service';
import { useFormSettingsRegistry } from '../../../utils/formSettingsRegistry';

// Matches the num_reviews_required default in
// api/app/forms/settings_registry.py, which applies when the setting has never
// been saved.
const DEFAULT_REVIEWS_REQUIRED = 3;

const ReviewsRequiredField = ({ value, onChange, t }) => {
  // Held as text so the field can be cleared while typing; only a whole number
  // of at least 1 is written back to the form.
  const [text, setText] = useState(String(value || DEFAULT_REVIEWS_REQUIRED));
  const parsed = Number(text);
  const valid = Number.isInteger(parsed) && parsed >= 1;

  const handleChange = (e) => {
    setText(e.target.value);
    const next = Number(e.target.value);
    if (Number.isInteger(next) && next >= 1) onChange(next);
  };

  return (
    <div>
      <label htmlFor="num-reviews-required" className="block text-sm font-medium text-foreground mb-2">
        {t('Reviews required per application')}
      </label>
      <input
        id="num-reviews-required"
        type="number"
        min="1"
        step="1"
        value={text}
        onChange={handleChange}
        aria-invalid={!valid}
        className={`w-32 px-3 py-2 border rounded-md text-sm bg-white focus:outline-none focus:ring-2 focus:ring-ring ${valid ? 'border-border' : 'border-error'}`}
      />
      <span className={`block text-xs mt-1 ${valid ? 'text-muted-foreground' : 'text-error'}`}>
        {valid
          ? t('Applications stop being offered for assignment once they have this many reviewers, and count as fully reviewed once this many reviews are submitted.')
          : t('Enter a whole number of at least 1.')}
      </span>
    </div>
  );
};

const FormSettingsPanel = ({ form, onChange, onClose, t, eventId, languages = [] }) => {
  const [availableForms, setAvailableForms] = useState([]);
  const [loadingForms, setLoadingForms] = useState(false);
  const { decisions: DECISIONS, eventRoles, appliesTo } = useFormSettingsRegistry();

  useEffect(() => {
    const fetchAvailableForms = async () => {
      setLoadingForms(true);
      try {
        // Scoped to this event - an unscoped list would offer every form in the
        // system as a link target, leaking other events' form names and
        // allowing links across events.
        const response = await formServices.getFormList(eventId, { is_active: true });
        if (response.forms) {
          setAvailableForms(response.forms.filter(f => f.id !== form.id));
        }
      } catch (error) {
        console.error('Error fetching forms:', error);
      } finally {
        setLoadingForms(false);
      }
    };
    if (eventId) fetchAvailableForms();
  }, [form.id, eventId]);

  const handleChange = (field, value) => onChange(field, value);
  const handleSettingsChange = (settingKey, value) =>
    onChange('settings', { ...form.settings, [settingKey]: value });

  const sectionHeadingCls = "text-base font-semibold text-foreground mt-0 mb-4 pb-2 border-b-2 border-border";

  const ToggleRow = ({ checked, onChange: onChangeProp, title, description }) => (
    <label className="flex items-center gap-4 p-4 border border-border rounded-lg cursor-pointer hover:bg-surface-low transition-colors mb-3 last:mb-0">
      <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChangeProp(e.target.checked)} />
      <span className="form-toggle" />
      <div className="flex flex-col gap-0.5 flex-1">
        <span className="font-medium text-foreground text-sm">{title}</span>
        <span className="text-sm text-muted-foreground leading-snug">{description}</span>
      </div>
    </label>
  );

  return (
    /* Overlay */
    <div className="fixed inset-0 bg-black/50 flex justify-end z-[1000]" onClick={onClose}>
      {/* Panel */}
      <div
        className="bg-white w-full max-w-[500px] h-screen overflow-y-auto shadow-elevated flex flex-col animate-slide-in-panel"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex justify-between items-center px-6 py-5 border-b border-border bg-surface flex-shrink-0">
          <h2 className="text-xl font-semibold text-foreground m-0">{t('Form Settings')}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('Close')}
            className="p-2 text-muted-foreground hover:text-foreground text-xl transition-colors border-none bg-transparent cursor-pointer"
          >
            <i className="fas fa-times"></i>
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-6">
          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Display Settings')}</h3>
            <ToggleRow
              checked={form.settings.page_per_section || false}
              onChange={(v) => handleSettingsChange('page_per_section', v)}
              title={t('Display each section as a separate page')}
              description={t('Users will navigate between sections using Next/Previous buttons')}
            />
          </section>

          {appliesTo('num_reviews_required', form.form_type) && (
            <section className="mb-8">
              <h3 className={sectionHeadingCls}>{t('Review Settings')}</h3>
              <ReviewsRequiredField
                value={form.settings.num_reviews_required}
                onChange={(v) => handleSettingsChange('num_reviews_required', v)}
                t={t}
              />
              <ToggleRow
                checked={form.settings.review_each_version || false}
                onChange={(v) => handleSettingsChange('review_each_version', v)}
                title={t('Start a new review round for each version')}
                description={t('When an applicant resubmits with changes, reviewers are assigned again and read the version they were assigned. Reviews of earlier versions are kept as history.')}
              />
            </section>
          )}

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Submission Settings')}</h3>
            <ToggleRow
              checked={form.multiple_responses || false}
              onChange={(v) => handleChange('multiple_responses', v)}
              title={t('Allow multiple responses')}
              description={t('Users can submit the form multiple times')}
            />
            <ToggleRow
              checked={form.allow_edits !== false}
              onChange={(v) => handleChange('allow_edits', v)}
              title={t('Allow editing after submission')}
              description={t('Users can edit their responses after submitting. If disabled, responses cannot be edited once submitted.')}
            />
          </section>

          {appliesTo('decision_options', form.form_type) && (
            <section className="mb-8">
              <h3 className={sectionHeadingCls}>{t('Decisions')}</h3>
              <p className="text-sm text-muted-foreground mb-3">
                {t('The decisions that can be recorded on a response, and what recording each one does. With none chosen, no decision can be recorded.')}
                {' '}{t('A decision without a name of its own is shown with its default name.')}
              </p>
              <div className="grid grid-cols-1 gap-3">
                {DECISIONS.map(({ value, label }) => {
                  const options = form.settings.decision_options || [];
                  const option = options.find(o => o.status === value);
                  // Options stay in the order of DECISIONS however they are ticked.
                  const save = (changed) => handleSettingsChange(
                    'decision_options',
                    DECISIONS
                      .map(d => (d.value === value ? changed : options.find(o => o.status === d.value)))
                      .filter(Boolean)
                  );
                  return (
                    <div key={value}>
                      <label className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
                        <input
                          type="checkbox"
                          checked={!!option}
                          onChange={(e) => save(e.target.checked ? { status: value, notify: true, final: false } : null)}
                        />
                        {t(label)}
                      </label>
                      {option && (
                        <div className="ml-6 mt-1 flex flex-wrap gap-x-5 gap-y-1">
                          <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
                            <input
                              type="checkbox"
                              checked={!!option.notify}
                              onChange={(e) => save({ ...option, notify: e.target.checked })}
                            />
                            {t('Email the applicant by default')}
                          </label>
                          <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
                            <input
                              type="checkbox"
                              checked={!!option.final}
                              onChange={(e) => save({ ...option, final: e.target.checked })}
                            />
                            {t('Ends the review')}
                          </label>
                          {languages.map(language => (
                            <label key={language.code} className="flex items-center gap-2 text-xs text-muted-foreground w-full">
                              <span className="w-28 shrink-0">{t('Name shown')} ({language.code})</span>
                              <input
                                type="text"
                                maxLength={100}
                                className="flex-1 px-2 py-1 border border-border rounded text-xs text-foreground"
                                placeholder={t(label)}
                                value={(option.label && option.label[language.code]) || ''}
                                onChange={(e) => {
                                  const names = { ...(option.label || {}), [language.code]: e.target.value };
                                  if (!e.target.value.trim()) delete names[language.code];
                                  const { label: _unused, ...rest } = option;
                                  save(Object.keys(names).length ? { ...rest, label: names } : rest);
                                }}
                              />
                            </label>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {appliesTo('lock_until_revision', form.form_type) && (
            <section className="mb-8">
              <h3 className={sectionHeadingCls}>{t('Lock until revision')}</h3>
              <p className="text-sm text-muted-foreground mb-3">
                {t('Once submitted, a response stays locked until its latest decision is one of these. With none chosen, there is no lock.')}
              </p>
              <div className="grid grid-cols-1 gap-2">
                {DECISIONS.map(({ value, label }) => {
                  const selected = form.settings.lock_until_revision || [];
                  return (
                    <label key={value} className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
                      <input
                        type="checkbox"
                        checked={selected.includes(value)}
                        onChange={(e) => handleSettingsChange(
                          'lock_until_revision',
                          e.target.checked
                            ? DECISIONS.map(d => d.value).filter(v => v === value || selected.includes(v))
                            : selected.filter(v => v !== value)
                        )}
                      />
                      {t(label)}
                    </label>
                  );
                })}
              </div>
            </section>
          )}

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Notifications')}</h3>
            <p className="text-sm text-muted-foreground mb-3">
              {t('Email the people with these event roles whenever someone submits a response to this form, including a new version.')}
              {' '}{t('Nobody is emailed until you choose a role.')}
            </p>
            <div className="grid grid-cols-2 gap-2">
              {eventRoles.map(({ role, label }) => {
                const selected = form.settings.notify_roles_on_submit || [];
                return (
                  <label key={role} className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selected.includes(role)}
                      onChange={(e) => handleSettingsChange(
                        'notify_roles_on_submit',
                        e.target.checked ? [...selected, role] : selected.filter(r => r !== role)
                      )}
                    />
                    {t(label)}
                  </label>
                );
              })}
            </div>
            {(form.settings.notify_roles_on_submit || []).includes('reviewer') && (
              <p className="text-sm text-amber-700 mt-3">
                {t('The email names the person who submitted, so reviewers would learn who wrote each paper or review.')}
              </p>
            )}
          </section>

          <section className="mb-8">
            <VisibilityExpressionEditor
              expression={form.visibility_expression}
              onChange={(value) => handleChange('visibility_expression', value)}
              scope="form"
              eventId={eventId}
            />
          </section>

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Form Linking')}</h3>
            <div className="mb-4">
              <label className="block text-sm font-medium text-foreground mb-2">{t('Link to Form')}</label>
              <select
                value={form.linked_form_id || ''}
                onChange={(e) => handleChange('linked_form_id', e.target.value ? parseInt(e.target.value) : null)}
                disabled={loadingForms}
                className="w-full px-3 py-2 border border-border rounded-md text-sm bg-white cursor-pointer focus:outline-none focus:ring-2 focus:ring-ring disabled:bg-surface disabled:cursor-not-allowed"
              >
                <option value="">{t('No linked form')}</option>
                {availableForms.map(f => (
                  <option key={f.id} value={f.id}>
                    {typeof f.name === 'object' ? (f.name.en || Object.values(f.name)[0]) : f.name}
                  </option>
                ))}
              </select>
              <span className="block text-xs text-muted-foreground italic mt-1">
                {t('Link this form to another form to pre-populate responses')}
              </span>
            </div>
          </section>

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Form Status')}</h3>
            <ToggleRow
              checked={form.is_open || false}
              onChange={(v) => handleChange('is_open', v)}
              title={t('Form is open')}
              description={t('Users can submit responses to this form')}
            />
            <ToggleRow
              checked={form.is_active || false}
              onChange={(v) => handleChange('is_active', v)}
              title={t('Form is active')}
              description={t('Inactive forms are hidden from users')}
            />
          </section>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-border bg-surface flex-shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="w-full py-3 bg-primary text-white rounded-md font-medium text-sm hover:bg-primary-container transition-colors"
          >
            {t('Close')}
          </button>
        </div>
      </div>
    </div>
  );
};

export default FormSettingsPanel;
