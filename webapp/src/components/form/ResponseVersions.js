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
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState(null);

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

  const fileQuestionIds = new Set(
    ((form && form.sections) || []).flatMap(section => section.questions || [])
      .filter(q => q.type === 'file' || q.type === 'multi-file')
      .map(q => q.id)
  );

  const shown = selected === CURRENT
    ? null
    : versions.find(v => String(v.version) === selected);
  const formatDate = (iso) => new Date(iso).toLocaleDateString(language);

  // The files of the version shown; "Current answers" stands for the latest
  // submitted version, since unsaved or unsubmitted edits have no stored copy.
  const downloadVersion = shown ? shown.version : latestVersion;
  const answersShown = shown ? shown.answers : response.answers || [];
  const hasFiles = answersShown.some(a => fileQuestionIds.has(a.question_id) && a.value && a.value !== '[]');

  const downloadFiles = async () => {
    setDownloading(true);
    setDownloadError(null);
    const result = await formResponseService.downloadVersionFiles(formId, responseId, downloadVersion);
    setDownloading(false);
    if (result.error) {
      setDownloadError(result.error);
      return;
    }
    const url = window.URL.createObjectURL(result.blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = result.filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  };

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

      {downloadVersion > 0 && hasFiles && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <button type="button" onClick={downloadFiles} disabled={downloading}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-border bg-white font-semibold text-foreground hover:bg-surface-low disabled:opacity-60">
            <i className={downloading ? 'fas fa-spinner fa-spin' : 'fas fa-file-archive'} />
            {t('Download all files (version {{number}})', { number: downloadVersion })}
          </button>
          {downloadError && <span className="text-error">{downloadError}</span>}
        </div>
      )}

      <ResponseAnswers
        form={form}
        answers={shown ? shown.answers : response.answers}
        language={language}
        removedQuestions={(shown && shown.removed_questions) || []}
      />
    </div>
  );
}
