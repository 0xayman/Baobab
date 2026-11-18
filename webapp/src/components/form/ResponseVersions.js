import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { formResponseService } from "../../services/formResponse";
import ResponseAnswers from "./ResponseAnswers";

const CURRENT = 'current';

/**
 * A response's answers, with a selector for its earlier submitted versions.
 * The selector only appears once the response has more than one version;
 * until then this renders the current answers exactly as ResponseAnswers does.
 */
export default function ResponseVersions({ formId, response, form, language = 'en' }) {
  const { t } = useTranslation();
  const [versions, setVersions] = useState([]);
  const [selected, setSelected] = useState(CURRENT);
  const [error, setError] = useState(null);

  const responseId = response && response.id;
  const latestVersion = response ? response.version : 0;
  const hasHistory = latestVersion > 1;

  useEffect(() => {
    setSelected(CURRENT);
    setVersions([]);
    setError(null);
    if (!hasHistory) return;
    let cancelled = false;
    formResponseService.getResponseVersions(formId, responseId).then(result => {
      if (cancelled) return;
      if (result.error) {
        setError(result.error);
      } else {
        setVersions(result.versions);
      }
    });
    return () => { cancelled = true; };
  }, [formId, responseId, latestVersion, hasHistory]);

  if (!response) return null;

  const shown = selected === CURRENT
    ? null
    : versions.find(v => String(v.version) === selected);
  const formatDate = (iso) => new Date(iso).toLocaleDateString(language);

  return (
    <div className="space-y-4">
      {versions.length > 1 && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label htmlFor={`response-version-${responseId}`} className="font-semibold text-foreground">
            {t('Version')}
          </label>
          <select
            id={`response-version-${responseId}`}
            value={selected}
            onChange={e => setSelected(e.target.value)}
            className="rounded-lg border border-border bg-white px-3 py-1.5 text-sm"
          >
            <option value={CURRENT}>{t('Current answers')}</option>
            {[...versions].reverse().map(v => (
              <option key={v.version} value={String(v.version)}>
                {t('Version {{number}}, submitted {{date}}', {
                  number: v.version, date: formatDate(v.submitted_timestamp)
                })}
              </option>
            ))}
          </select>
        </div>
      )}

      {error && (
        <p className="text-sm text-error">{t('Earlier versions could not be loaded.')} {error}</p>
      )}

      {shown && (
        <div className="flex items-center gap-3 p-3 rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-sm text-left">
          <i className="fas fa-history" />
          {t('You are viewing version {{number}} of {{total}}, submitted {{date}}. It is read-only.', {
            number: shown.version, total: versions.length, date: formatDate(shown.submitted_timestamp)
          })}
        </div>
      )}

      <ResponseAnswers
        form={form}
        answers={shown ? shown.answers : response.answers}
        language={language}
      />
    </div>
  );
}
