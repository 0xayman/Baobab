import React, { Component } from 'react';
import { withTranslation } from 'react-i18next';
import FormResponseDetailComponent from '../formResponseDetail/components/FormResponseDetailComponent';
import { formResponseService } from '../../services/formResponse';
import { tagsService } from '../../services/tags/tags.service';
import { outcomeService } from '../../services/outcome/outcome.service';
import { ConfirmModal } from '../../components/Modal';
import TagSelectorDialog from '../../components/TagSelectorDialog';
import FormTextBox from '../../components/form/FormTextBox';
import moment from 'moment';
import { formatUserName } from "../../utils/userName";
import { isEventAdmin } from "../../utils/user";

const OUTCOME_OPTIONS = {
  JOURNAL: [
    { value: 'ACCEPTED', label: 'Accept' },
    { value: 'ACCEPT_W_REVISION', label: 'Accept with Minor Revision' },
    { value: 'REJECT_W_ENCOURAGEMENT', label: 'Reject with Encouragement to Resubmit' },
    { value: 'REJECTED', label: 'Reject' }
  ],
  CALL: [
    { value: 'ACCEPTED', label: 'Accept' },
    { value: 'REJECTED', label: 'Reject' }
  ],
  EVENT: [
    { value: 'REJECTED', label: 'Reject' },
    { value: 'WAITLIST', label: 'Waitlist' }
  ]
};

// Button and badge wording for every decision a form can offer.
const DECISION_LABELS = {
  ACCEPTED: 'Accept',
  ACCEPT_W_REVISION: 'Accept with Minor Revision',
  REJECT_W_ENCOURAGEMENT: 'Reject with Encouragement to Resubmit',
  REJECTED: 'Reject',
  WAITLIST: 'Waitlist'
};

// Decisions that email the person unless the editor says otherwise, on forms
// that don't set decision_options.
const EMAILED_BY_DEFAULT = ['REJECTED', 'WAITLIST'];

function hasDecisionOptions(form) {
  const options = form && form.settings && form.settings.decision_options;
  return !!(options && options.length > 0);
}

// The form's decision_options setting when it has one, else the event type's.
function decisionOptions(form, eventType) {
  const options = form && form.settings && form.settings.decision_options;
  if (options && options.length > 0) {
    return options.map(value => ({ value, label: DECISION_LABELS[value] || value }));
  }
  return OUTCOME_OPTIONS[eventType] || [];
}

function outcomeVariant(status) {
  if (status === 'ACCEPTED') return 'bg-green-50 text-green-700 border-green-200';
  if (status === 'REJECTED') return 'bg-error/10 text-error border-error/20';
  return 'bg-amber-50 text-amber-700 border-amber-200';
}

class ApplicationFormResponsePage extends Component {
  constructor(props) {
    super(props);
    this.state = {
      allTags: [],
      outcome: null,
      reviewers: [],
      reviewerEmail: '',
      tagSelectorVisible: false,
      confirmRemoveTagVisible: false,
      confirmRemoveReviewerVisible: false,
      tagToRemove: null,
      reviewerToRemove: null,
      error: null,
      reviewerError: null,
      reviewerSuccess: false,
      assigningReviewer: false,
      expandedReviewer: null,
      changingDecision: false,
      pendingDecision: null,
      notifyApplicant: false,
      savingDecision: false,
    };
  }

  getFormId() {
    return this.props.formId || (this.props.match && this.props.match.params.formId);
  }

  getResponseId() {
    return this.props.responseId || (this.props.match && this.props.match.params.responseId);
  }

  // A review manager takes no part in the review of their own paper; the API
  // refuses them its tags, reviewers and decision. Event admins are not held
  // to this.
  isOwnPaper = (response) => {
    const { user, event } = this.props;
    return !!(user && response && response.user_id === user.id && !isEventAdmin(user, event));
  };

  loadAdminData = (response) => {
    const { event } = this.props;
    if (!event || !response || this.isOwnPaper(response)) return;
    const formId = this.getFormId();
    const responseId = response.id;

    Promise.all([
      tagsService.getTagList(event.id),
      outcomeService.getOutcome(event.id, response.user_id, response.id),
      formResponseService.getResponseReviews(formId, responseId, event.id)
    ]).then(([tagsRes, outcomeRes, reviewsRes]) => {
      this.setState({
        allTags: tagsRes.tags || [],
        outcome: outcomeRes.status === 200 ? outcomeRes.outcome : null,
        reviewers: reviewsRes.reviews || []
      });
    });
  };

  onAddTag = (tag) => {
    const { event } = this.props;
    const formId = this.getFormId();
    const responseId = this.getResponseId();
    formResponseService.tagFormResponse(formId, responseId, event.id, tag.id)
      .then(res => {
        this.setState({ tagSelectorVisible: false });
        if (!res.error && this._reloadData) this._reloadData();
        else if (res.error) this.setState({ error: res.error });
      });
  };

  onConfirmRemoveTag = () => {
    const { event } = this.props;
    const formId = this.getFormId();
    const responseId = this.getResponseId();
    formResponseService.removeFormResponseTag(formId, responseId, event.id, this.state.tagToRemove)
      .then(res => {
        this.setState({ confirmRemoveTagVisible: false, tagToRemove: null });
        if (!res.error && this._reloadData) this._reloadData();
        else if (res.error) this.setState({ error: res.error });
      });
  };

  onUpdateStatus = (is_submitted, is_withdrawn) => {
    const { event } = this.props;
    const formId = this.getFormId();
    const responseId = this.getResponseId();
    const patch = {};
    if (is_submitted !== undefined) patch.is_submitted = is_submitted;
    if (is_withdrawn !== undefined) patch.is_withdrawn = is_withdrawn;
    formResponseService.adminUpdateResponseStatus(formId, responseId, event.id, patch)
      .then(res => {
        if (!res.error && this._reloadData) this._reloadData();
        else if (res.error) this.setState({ error: res.error });
      });
  };

  onChooseOutcome = (outcomeValue, form) => {
    this.setState({
      pendingDecision: outcomeValue,
      notifyApplicant: hasDecisionOptions(form) || EMAILED_BY_DEFAULT.includes(outcomeValue)
    });
  };

  onAssignOutcome = () => {
    const { event } = this.props;
    const { pendingDecision, notifyApplicant } = this.state;
    const userId = this._currentResponse && this._currentResponse.user_id;
    const responseId = this._currentResponse && this._currentResponse.id;
    this.setState({ savingDecision: true });
    outcomeService.assignOutcome(userId, event.id, pendingDecision, responseId, notifyApplicant)
      .then(res => {
        this.setState({ savingDecision: false });
        if (res.status === 201) {
          this.setState({ outcome: res.outcome, changingDecision: false, pendingDecision: null });
        }
        else this.setState({ error: res.error });
      });
  };

  onAssignReviewer = () => {
    const { event } = this.props;
    const formId = this.getFormId();
    const responseId = this.getResponseId();
    const email = this.state.reviewerEmail.trim();
    if (!email) return;
    this.setState({ assigningReviewer: true, reviewerError: null, reviewerSuccess: false });
    formResponseService.assignResponseReviewer(formId, responseId, event.id, email)
      .then(res => {
        if (!res.error) {
          this.setState({
            reviewers: [...this.state.reviewers, res.reviewer],
            reviewerEmail: '',
            reviewerSuccess: true,
            assigningReviewer: false
          });
        } else {
          this.setState({ reviewerError: res.error, assigningReviewer: false });
        }
      });
  };

  onConfirmRemoveReviewer = () => {
    const { event } = this.props;
    const formId = this.getFormId();
    const responseId = this.getResponseId();
    formResponseService.removeResponseReviewer(formId, responseId, event.id, this.state.reviewerToRemove)
      .then(res => {
        if (!res.error) {
          this.setState(prev => ({
            reviewers: prev.reviewers.filter(r => !(
              r.reviewer_user_id === prev.reviewerToRemove && !r.is_submitted && r.is_current_version !== false
            )),
            confirmRemoveReviewerVisible: false,
            reviewerToRemove: null
          }));
        } else {
          this.setState({ error: res.error, confirmRemoveReviewerVisible: false });
        }
      });
  };

  renderStatusPanel(response, t) {
    const { is_submitted, is_withdrawn } = response;
    return (
      <div className="bg-white rounded-2xl shadow-sm border border-border p-5 space-y-3">
        <h3 className="font-bold text-sm text-foreground">{t('Response Status')}</h3>
        <div className="flex flex-wrap gap-2">
          {is_withdrawn && (
            <button onClick={() => this.onUpdateStatus(undefined, false)}
                    className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors">
              {t('Un-withdraw')}
            </button>
          )}
          {!is_withdrawn && is_submitted && (
            <>
              <button onClick={() => this.onUpdateStatus(false, undefined)}
                      className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-border text-foreground hover:bg-surface-high transition-colors">
                {t('Un-submit')}
              </button>
              <button onClick={() => this.onUpdateStatus(undefined, true)}
                      className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-error/10 text-error border border-error/20 hover:bg-error/20 transition-colors">
                {t('Withdraw')}
              </button>
            </>
          )}
          {!is_withdrawn && !is_submitted && (
            <>
              <button onClick={() => this.onUpdateStatus(true, undefined)}
                      className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors">
                {t('Submit')}
              </button>
              <button onClick={() => this.onUpdateStatus(undefined, true)}
                      className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-error/10 text-error border border-error/20 hover:bg-error/20 transition-colors">
                {t('Withdraw')}
              </button>
            </>
          )}
        </div>
      </div>
    );
  }

  renderTagsPanel(response, t) {
    const { allTags } = this.state;
    const responseTags = response.tags || [];
    const assignableTags = allTags.filter(tag =>
      tag.tag_type === 'RESPONSE' && !responseTags.some(rt => rt.id === tag.id)
    );

    return (
      <div className="bg-white rounded-2xl shadow-sm border border-border p-5 space-y-3">
        <h3 className="font-bold text-sm text-foreground">{t('Tags')}</h3>
        <div className="flex flex-wrap gap-1.5">
          {responseTags.map(tag => (
            <span
              key={tag.id}
              onClick={() => this.setState({ confirmRemoveTagVisible: true, tagToRemove: tag.id })}
              className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-primary/10 text-primary border border-primary/20 cursor-pointer hover:bg-primary/20 transition-colors"
            >
              {tag.name} ×
            </span>
          ))}
          <button
            onClick={() => this.setState({ tagSelectorVisible: true })}
            className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold border border-dashed border-primary/40 text-primary hover:bg-primary/5 transition-colors"
          >
            + {t('Add tag')}
          </button>
        </div>

        {this.state.tagSelectorVisible && (
          <TagSelectorDialog
            tags={assignableTags}
            visible={this.state.tagSelectorVisible}
            onCancel={() => this.setState({ tagSelectorVisible: false })}
            onSelectTag={this.onAddTag}
          />
        )}
        <ConfirmModal
          visible={this.state.confirmRemoveTagVisible}
          onOK={this.onConfirmRemoveTag}
          onCancel={() => this.setState({ confirmRemoveTagVisible: false, tagToRemove: null })}
          okText={t('Yes')}
          cancelText={t('No')}
        >
          <p>{t('Are you sure you want to remove this tag?')}</p>
        </ConfirmModal>
      </div>
    );
  }

  renderOutcomePanel(response, form, t) {
    const eventType = this.props.event && this.props.event.event_type;
    const outcomeOptions = decisionOptions(form, eventType);
    const { outcome, changingDecision, pendingDecision, notifyApplicant } = this.state;
    const decided = outcome && outcome.status && outcome.status !== 'REVIEW';

    if (!response.is_submitted || response.is_withdrawn) return null;

    return (
      <div className="bg-white rounded-2xl shadow-sm border border-border p-5 space-y-3">
        <h3 className="font-bold text-sm text-foreground">{t('Outcome')}</h3>
        {decided && (
          <div className="space-y-2">
            <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-semibold border ${outcomeVariant(outcome.status)}`}>
              {t(DECISION_LABELS[outcome.status] || outcome.status)}
            </span>
            {outcome.timestamp && (
              <p className="text-xs text-muted-foreground">
                {moment(outcome.timestamp).format('D MMM YYYY, H:mm')}
                {outcome.form_response_version ? ` · ${t('Version {{number}}', { number: outcome.form_response_version })}` : ''}
              </p>
            )}
            {!changingDecision && outcomeOptions.length > 0 && (
              <button
                type="button"
                onClick={() => this.setState({ changingDecision: true })}
                className="text-xs font-semibold text-primary hover:underline"
              >
                {t('Change decision')}
              </button>
            )}
          </div>
        )}
        {pendingDecision ? (
          <div className="space-y-3 border border-border rounded-lg p-3">
            <p className="text-sm text-foreground">
              {t('Record this decision: {{decision}}', {
                decision: t((outcomeOptions.find(o => o.value === pendingDecision) || {}).label || pendingDecision)
              })}
            </p>
            <label className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={notifyApplicant}
                onChange={(e) => this.setState({ notifyApplicant: e.target.checked })}
              />
              {t('Notify the applicant by email')}
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={this.onAssignOutcome}
                disabled={this.state.savingDecision}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                {t('Confirm')}
              </button>
              <button
                type="button"
                onClick={() => this.setState({ pendingDecision: null })}
                className="px-3 py-1.5 text-xs font-semibold text-muted-foreground hover:underline"
              >
                {t('Cancel')}
              </button>
            </div>
          </div>
        ) : decided && !changingDecision ? null : outcomeOptions.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {outcomeOptions.filter(opt => !decided || opt.value !== outcome.status).map(opt => (
              <button
                key={opt.value}
                onClick={() => this.onChooseOutcome(opt.value, form)}
                className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-border text-foreground hover:bg-surface-high transition-colors"
              >
                {t(opt.label)}
              </button>
            ))}
            {changingDecision && (
              <button
                type="button"
                onClick={() => this.setState({ changingDecision: false })}
                className="px-3 py-1.5 text-xs font-semibold text-muted-foreground hover:underline"
              >
                {t('Cancel')}
              </button>
            )}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">{t('No outcome options configured for this event type.')}</p>
        )}
      </div>
    );
  }

  renderReviewersPanel(t) {
    const { reviewers, reviewerEmail, reviewerError, reviewerSuccess, assigningReviewer } = this.state;

    return (
      <div className="bg-white rounded-2xl shadow-sm border border-border p-5 space-y-4">
        <h3 className="font-bold text-sm text-foreground">{t('Reviewers')}</h3>
        <div className="space-y-2">
          {reviewers.length === 0 && (
            <p className="text-xs text-muted-foreground">{t('No reviewers assigned.')}</p>
          )}
          {reviewers.map(r => {
            const answers = r.answers || [];
            // With review rounds, one reviewer can have a review per version.
            const rowKey = r.review_response_id || r.reviewer_user_id;
            const isHistory = r.is_current_version === false;
            const isExpanded = this.state.expandedReviewer === rowKey;
            const statusLabel = r.is_submitted ? t('Completed') : r.status === 'in_progress' ? t('In progress') : t('Not Started');
            return (
              <div key={rowKey} className={`text-sm border border-border/60 rounded-lg ${isHistory ? 'opacity-70' : ''}`}>
                <div className="flex items-center justify-between gap-2 px-3 py-2">
                  <button
                    type="button"
                    className="flex-1 min-w-0 text-left disabled:cursor-default"
                    onClick={() => this.setState({ expandedReviewer: isExpanded ? null : rowKey })}
                    disabled={answers.length === 0}
                    aria-expanded={isExpanded}
                  >
                    <span className="block font-medium">{formatUserName(r.user_title, r.firstname, r.lastname)}</span>
                    <span className="flex items-center gap-2 text-xs">
                      <span className={`font-semibold ${r.is_submitted ? 'text-green-600' : 'text-muted-foreground'}`}>
                        {statusLabel}
                      </span>
                      {r.response_version != null && (
                        <span className="text-muted-foreground">
                          {t('Version {{version}}', { version: r.response_version })}
                          {isHistory && ` (${t('earlier version')})`}
                        </span>
                      )}
                      {r.is_submitted && r.total_score !== undefined && (
                        <span className="text-muted-foreground">
                          {t('Score')}: <span className="font-bold text-foreground">{r.total_score}</span>
                        </span>
                      )}
                      {answers.length > 0 && (
                        <i className={`fas fa-chevron-${isExpanded ? 'up' : 'down'} ml-auto text-[0.65rem] text-muted-foreground`} />
                      )}
                    </span>
                  </button>
                  {!r.is_submitted && !isHistory && (
                    <button
                      onClick={() => this.setState({ confirmRemoveReviewerVisible: true, reviewerToRemove: r.reviewer_user_id })}
                      className="text-muted-foreground hover:text-error transition-colors"
                      title={t('Remove reviewer')}
                    >
                      <i className="far fa-trash-alt text-xs"></i>
                    </button>
                  )}
                </div>
                {isExpanded && (
                  <dl className="px-3 pb-3 space-y-2 border-t border-border/40 pt-2">
                    {answers.map(a => (
                      <div key={a.question_id}>
                        <dt className="text-xs font-semibold text-muted-foreground">
                          {a.headline}{a.weight > 0 && <span className="ml-1">(×{a.weight})</span>}
                        </dt>
                        <dd className="text-sm text-foreground whitespace-pre-wrap">{a.display_value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>
            );
          })}
        </div>

        <div className="space-y-2 pt-2 border-t border-border/40">
          <p className="text-xs font-semibold text-foreground/70">{t('Assign Reviewer')}</p>
          <FormTextBox
            id="reviewerEmail"
            name="reviewerEmail"
            placeholder={t('Reviewer email')}
            value={reviewerEmail}
            onChange={e => this.setState({ reviewerEmail: e.target.value, reviewerError: null, reviewerSuccess: false })}
          />
          <button
            onClick={this.onAssignReviewer}
            disabled={!reviewerEmail || assigningReviewer}
            className="w-full px-3 py-2 text-xs font-semibold rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
          >
            {assigningReviewer ? t('Assigning...') : t('Assign')}
          </button>
          {reviewerError && (
            <p className="text-xs text-error">{reviewerError}</p>
          )}
          {reviewerSuccess && (
            <p className="text-xs text-green-600">{t('Reviewer assigned successfully.')}</p>
          )}
        </div>

        <ConfirmModal
          visible={this.state.confirmRemoveReviewerVisible}
          onOK={this.onConfirmRemoveReviewer}
          onCancel={() => this.setState({ confirmRemoveReviewerVisible: false, reviewerToRemove: null })}
          okText={t('Yes')}
          cancelText={t('No')}
        >
          <p>{t('Are you sure you want to remove this reviewer?')}</p>
        </ConfirmModal>
      </div>
    );
  }

  onResponseLoad = (response, form, reloadData) => {
    this._reloadData = reloadData;
    const samePaper = this._currentResponse && this._currentResponse.id === response.id;
    this._currentResponse = response;
    if (!samePaper) this.setState({ outcome: null, changingDecision: false, pendingDecision: null });
    this.loadAdminData(response);
  };

  renderAdminContent = (response, form, reloadData) => {
    const { t } = this.props;

    if (this.isOwnPaper(response)) {
      return (
        <div className="bg-white rounded-2xl shadow-sm border border-border p-5 text-sm text-muted-foreground">
          {t('This is your own submission. Another review manager or an event admin handles its review.')}
        </div>
      );
    }

    return (
      <>
        {this.state.error && (
          <div className="bg-error/10 text-error border border-error/20 p-3 rounded-xl text-xs">
            {this.state.error}
          </div>
        )}
        {isEventAdmin(this.props.user, this.props.event) && this.renderStatusPanel(response, t)}
        {this.renderTagsPanel(response, t)}
        {this.renderOutcomePanel(response, form, t)}
        {this.renderReviewersPanel(t)}
      </>
    );
  };

  render() {
    const formId = this.getFormId();
    const responseId = this.getResponseId();

    return (
      <FormResponseDetailComponent
        {...this.props}
        formId={formId}
        responseId={responseId}
        onResponseLoad={this.onResponseLoad}
        renderAdminContent={this.renderAdminContent}
      />
    );
  }
}

export default withTranslation()(ApplicationFormResponsePage);
