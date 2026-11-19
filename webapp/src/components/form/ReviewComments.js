import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { formResponseService } from "../../services/formResponse";
import { getDownloadURL } from "../../utils/files";

function multiFiles(value) {
  try {
    const files = JSON.parse(value);
    return Array.isArray(files) ? files : [];
  } catch (e) {
    return [];
  }
}

/** The review answers a journal shares with a paper's author, by version. */
export default function ReviewComments({ formId, responseId }) {
  const { t } = useTranslation();
  const [versions, setVersions] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setVersions(null);
    setError(null);
    formResponseService.getReviewComments(formId, responseId).then(result => {
      if (cancelled) return;
      if (result.error) setError(result.error);
      else setVersions(result.versions);
    });
    return () => { cancelled = true; };
  }, [formId, responseId]);

  if (error) return <p className="text-sm text-error">{error}</p>;
  if (versions === null) return <p className="text-sm text-muted-foreground">{t('Loading...')}</p>;
  if (versions.length === 0) {
    return <p className="text-sm text-muted-foreground">{t('No reviews have been shared with you yet.')}</p>;
  }

  return (
    <div className="space-y-6">
      {versions.map(version => (
        <section key={version.version} className="space-y-3">
          <h3 className="font-semibold text-foreground">{t('Version {{number}}', { number: version.version })}</h3>
          {version.reviews.map(review => (
            <div key={review.reviewer} className="border border-border rounded-lg p-4 space-y-3">
              <h4 className="text-sm font-semibold text-foreground">
                {t('Reviewer {{number}}', { number: review.reviewer })}
              </h4>
              {review.answers.map(answer => (
                <div key={answer.question_id}>
                  <p className="text-xs font-semibold text-muted-foreground">{answer.headline}</p>
                  {answer.type === 'file' ? (
                    <a href={getDownloadURL(answer.value)} target="_blank" rel="noopener noreferrer"
                       className="text-sm text-primary hover:underline">
                      {answer.display_value}
                    </a>
                  ) : answer.type === 'multi-file' ? (
                    <ul className="text-sm space-y-1">
                      {multiFiles(answer.value).map((file, i) => (
                        <li key={i}>
                          <a href={getDownloadURL(JSON.stringify(file))} target="_blank" rel="noopener noreferrer"
                             className="text-primary hover:underline">
                            {file.name}
                          </a>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-foreground whitespace-pre-wrap">{answer.display_value}</p>
                  )}
                </div>
              ))}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
