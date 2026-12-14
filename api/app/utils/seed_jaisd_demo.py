"""`flask seed-jaisd-demo`: a journal with papers, versions and decisions, for
looking at the journal workflow by hand.

Creates one JOURNAL event in the organisation served at `localhost`, with a
paper submission form that allows several papers per author, a linked review
form with review rounds on, an editor (event admin), a review manager,
two reviewers and four authors whose papers are in different states. Every
account gets the password in BAOBAB_TEST_PASSWORD.

Safe to run repeatedly: an author who already has papers is left alone, so
anything changed by hand in the portal survives, and the command ends by
printing the current papers, versions and decisions. Pass --reset to delete
the journal's papers, reviews and decisions and seed them again.
"""
import os
from datetime import datetime, timedelta

import click

from app import app, db
from app.events.models import Event, EventRole, EventType
from app.forms.decision_options import option
from app.forms.notifications import EVENT_ROLES
from app.forms.models import Form, FormAnswer, FormQuestion, FormQuestionTranslation, FormResponse, FormResponseVersion
from app.forms.review_serializers import REVIEW_IDENTIFIER_KEY
from app.forms.versions import record_version
from app.organisation.models import Organisation
from app.outcome.models import Outcome, Status
from app.outcome.repository import OutcomeRepository
from app.users.models import AppUser
from app.utils.seed_agent import _questions, _role, _translated

EVENT_KEY = 'jaisd-demo'

# role key -> (email, first name, last name)
ACCOUNTS = {
    'editor': ('jaisd-editor@baobab.test', 'Esi', 'Editor'),
    'subeditor': ('jaisd-subeditor@baobab.test', 'Sena', 'Subeditor'),
    'reviewer': ('jaisd-reviewer@baobab.test', 'Rudo', 'Reviewer'),
    'reviewer2': ('jaisd-reviewer2@baobab.test', 'Sipho', 'Dlamini'),
    'author1': ('jaisd-author1@baobab.test', 'Amina', 'Osei'),
    'author2': ('jaisd-author2@baobab.test', 'Tendai', 'Moyo'),
    'author3': ('jaisd-author3@baobab.test', 'Fatou', 'Diallo'),
    'author4': ('jaisd-author4@baobab.test', 'Kwame', 'Mensah'),
}

# key, type, en headline, fr headline, options, settings
LETTER_KEY = 'letter_to_reviewers'

MANUSCRIPT_KEY = 'manuscript'
SOURCES_KEY = 'final_sources'
REVISION_DECISIONS = ['ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT']

# The files JAISD asks for, as on its live Ethics collection: the manuscript
# as a PDF at every round (a new one once a decision sends the paper back),
# a point-by-point letter to reviewers as a PDF when a revision is asked for,
# and the editable Word or zipped LaTeX sources once the paper is accepted.
PAPER_QUESTIONS = [
    (REVIEW_IDENTIFIER_KEY, 'short-text', 'Title', 'Titre', None, None),
    ('abstract', 'long-text', 'Abstract', 'Résumé', None, None),
    ('keywords', 'short-text', 'Keywords', 'Mots-clés', None, None),
    (MANUSCRIPT_KEY, 'file', 'Manuscript (PDF)', 'Manuscrit (PDF)', None,
     {'accepted_extensions': ['.pdf'], 'max_file_size_mb': 30, 'new_file_each_version': True}),
    (LETTER_KEY, 'file', 'Letter to reviewers (PDF)', 'Lettre aux évaluateurs (PDF)', None,
     {'accepted_extensions': ['.pdf'], 'max_file_size_mb': 30, 'new_file_each_version': True}),
    (SOURCES_KEY, 'file', 'Final source files (Word .docx or zipped LaTeX)',
     'Fichiers sources finaux (Word .docx ou LaTeX zippé)', None,
     {'accepted_extensions': ['.docx', '.zip'], 'max_file_size_mb': 30}),
]

# When the questions that aren't always asked appear, as visibility conditions
# on the paper's latest decision.
PAPER_VISIBILITY = {
    LETTER_KEY: {'decision_in': REVISION_DECISIONS},
    SOURCES_KEY: {'decision_in': ['ACCEPTED']},
}

# A "red flag" when an author ignores the submission rules (João, 23 Oct).
KEYWORDS_RULE = {
    'en': ('3 to 6 keywords, separated by commas.', 'Enter 3 to 6 keywords, separated by commas.'),
    'fr': ('3 à 6 mots-clés, séparés par des virgules.', 'Saisissez 3 à 6 mots-clés, séparés par des virgules.'),
}
KEYWORDS_PATTERN = r'\s*[^,]+(\s*,\s*[^,]+){2,5}\s*'

OVERLEAF_EN = ('https://www.overleaf.com/latex/templates/'
               'journal-of-artificial-intelligence-for-sustainable-development/zntcntqgtkdr')
OVERLEAF_OTHER = ('https://www.overleaf.com/latex/templates/'
                  'journal-of-artificial-intelligence-for-sustainable-development-jaisd-non-english-version/htbpxhwpzwnt')
PAPER_SECTION_TEXT = {
    'en': ('Prepare your paper with the JAISD template on Overleaf: [English version]({}) or '
           '[non-English version]({}). Upload the manuscript as a PDF of up to 30 MB. Once a decision asks '
           'for a revision, upload the revised PDF and a point-by-point letter to the reviewers; once your '
           'paper is accepted, upload its Word file or zipped LaTeX sources.').format(OVERLEAF_EN, OVERLEAF_OTHER),
    'fr': ('Préparez votre article avec le modèle JAISD sur Overleaf : [version anglaise]({}) ou '
           '[version non anglaise]({}). Téléversez le manuscrit en PDF, jusqu’à 30 Mo. Lorsqu’une décision '
           'demande une révision, téléversez le PDF révisé et une lettre de réponse point par point aux '
           'évaluateurs ; une fois l’article accepté, téléversez son fichier Word ou ses sources LaTeX '
           'zippées.').format(OVERLEAF_EN, OVERLEAF_OTHER),
}

AUTHOR_COMMENTS_KEY = 'author_comments'

REVIEW_QUESTIONS = [
    ('score', 'numeric', 'Overall score (1-5)', 'Note globale (1-5)', None,
     {'weight': 1, 'min_value': 1, 'max_value': 5, 'decimal_places': 0}),
    ('comments', 'long-text', 'Comments for the editor', "Commentaires pour l'éditeur", None, None),
    (AUTHOR_COMMENTS_KEY, 'long-text', 'Comments for the author', "Commentaires pour l'auteur", None,
     {'visible_to_applicant': True}),
]
AUTHOR_COMMENTS = 'Please describe the evaluation data in more detail and compare with earlier work.'

# One entry per author: the decision recorded for them (None for no decision)
# and their papers. A paper is a list of submissions, oldest first, each
# (days ago, answers by question key); an empty list is a draft that was never
# submitted, whose answers come from DRAFT_ANSWERS.
PAPERS = {
    'author1': (Status.ACCEPT_W_REVISION, [[
        (20, {
            REVIEW_IDENTIFIER_KEY: 'Low-resource speech recognition for Akan',
            'abstract': 'We train a speech recogniser for Akan from 40 hours of read speech '
                        'and compare three acoustic models.',
            'keywords': 'speech recognition, Akan, low-resource languages',
        }),
        (6, {
            REVIEW_IDENTIFIER_KEY: 'Low-resource speech recognition for Akan and Ewe',
            'abstract': 'We train speech recognisers for Akan and Ewe from 40 and 25 hours of '
                        'read speech, compare three acoustic models and report word error '
                        'rates on a new shared test set.',
            'keywords': 'speech recognition, Akan, Ewe, low-resource languages',
        }),
    ]]),
    'author2': (Status.REJECT_W_ENCOURAGEMENT, [[
        (15, {
            REVIEW_IDENTIFIER_KEY: 'Mobile-money transaction graphs for credit scoring',
            'abstract': 'We build borrower features from mobile-money transaction graphs and '
                        'test them on loans from one lender.',
            'keywords': 'credit scoring, mobile money, graph features',
        }),
    ]]),
    'author3': (None, [[
        (25, {
            REVIEW_IDENTIFIER_KEY: 'Mapping flood risk from satellite images',
            'abstract': 'A first study of flood mapping in the Niger delta from optical images.',
            'keywords': 'flood mapping, remote sensing',
        }),
        (12, {
            REVIEW_IDENTIFIER_KEY: 'Mapping flood risk from satellite images',
            'abstract': 'We map floods in the Niger delta from optical and radar images and '
                        'compare the maps with gauge readings from 2019 to 2023.',
            'keywords': 'flood mapping, remote sensing, radar',
        }),
        (3, {
            REVIEW_IDENTIFIER_KEY: 'Mapping flood risk in the Niger delta from radar images',
            'abstract': 'We map floods in the Niger delta from radar images, which see through '
                        'cloud, and compare the maps with gauge readings from 2019 to 2023.',
            'keywords': 'flood mapping, remote sensing, radar, Niger delta',
        }),
    ]]),
    'author4': (None, [
        [
            (4, {
                REVIEW_IDENTIFIER_KEY: 'A Swahili question-answering benchmark',
                'abstract': 'We release 12,000 Swahili questions with answers taken from news '
                            'articles and report baseline results.',
                'keywords': 'question answering, Swahili, benchmark',
            }),
        ],
        [],
    ]),
}

# (author, index of their paper) -> reviews of that paper, each
# (reviewer, version reviewed, days ago it was submitted or None, score, comments).
# The review form has review rounds on, so each version has its own round.
REVIEWS = {
    ('author1', 0): [
        ('reviewer', 1, 14, 3, 'Promising. Results for a second language would make the '
                               'comparison of acoustic models convincing.'),
        ('reviewer', 2, None, None, None),
    ],
    ('author2', 0): [
        ('reviewer', 1, 8, 2, 'The evaluation uses loans from one lender only.'),
    ],
    ('author3', 0): [
        ('reviewer', 1, 18, 2, 'Optical images are often clouded over in the flood season.'),
        ('reviewer2', 2, None, None, 'Radar helps. Still reading the comparison with gauge readings.'),
        ('reviewer', 3, None, None, None),
    ],
    ('author4', 0): [
        ('reviewer', 1, None, None, None),
    ],
}

DRAFT_ANSWERS = {
    REVIEW_IDENTIFIER_KEY: 'Crop disease detection on low-cost phones',
    'abstract': 'Draft abstract, still being written.',
}

JOURNAL_OPEN = datetime(2000, 12, 31)
FAR_FUTURE = datetime(2099, 12, 31)


def _user(org_id, role, password):
    email, first, last = ACCOUNTS[role]
    user = AppUser.query.filter_by(email=email, organisation_id=org_id).first()
    if user is None:
        user = AppUser(email, first, last, None, password, org_id)
        db.session.add(user)
    else:
        user.set_password(password)
        user.active = True
        user.is_deleted = False
    user.verify()
    db.session.flush()
    return user


def _event(org_id):
    event = Event.query.filter_by(key=EVENT_KEY).first()
    if event is None:
        # The dates the event settings page gives a journal, except that the
        # review and selection windows are open so the demo can be reviewed.
        event = Event(
            {'en': 'JAISD Demo Journal', 'fr': 'Revue de démonstration JAISD'},
            {'en': 'Seeded journal for looking at the journal workflow.',
             'fr': 'Revue créée pour examiner le flux de travail des revues.'},
            start_date=FAR_FUTURE, end_date=None,
            key=EVENT_KEY, organisation_id=org_id, email_from='noreply@baobab.test',
            url='https://baobab.test',
            application_open=JOURNAL_OPEN, application_close=FAR_FUTURE,
            review_open=JOURNAL_OPEN, review_close=FAR_FUTURE,
            selection_open=JOURNAL_OPEN, selection_close=FAR_FUTURE,
            offer_open=FAR_FUTURE, offer_close=FAR_FUTURE,
            registration_open=FAR_FUTURE, registration_close=FAR_FUTURE,
            event_type=EventType.JOURNAL, travel_grant=False,
            languages=['en', 'fr'], uses_new_forms=True)
        db.session.add(event)
    db.session.flush()
    return event


def _forms(event, created_by):
    """Create the paper and review forms on first run; leave them alone after."""
    paper_form = Form.query.filter_by(event_id=event.id, form_type='application').first()
    if paper_form is not None:
        review_form = Form.query.filter_by(event_id=event.id, form_type='review', stage=1).first()
        # A journal seeded before review rounds existed gets the setting too.
        review_form.settings = dict(review_form.settings or {}, review_each_version=True)
        return paper_form, review_form, {q.key: q for q in paper_form.questions}

    paper_form = Form(event.id, created_by.id, form_type='application',
                      multiple_responses=True, allow_edits=True)
    db.session.add(paper_form)
    db.session.flush()
    _translated(paper_form.id, 'Paper submission', "Soumission d'article")
    questions = _questions(paper_form, 'paper', 'Your paper', 'Votre article', PAPER_QUESTIONS)

    review_form = Form(event.id, created_by.id, form_type='review', stage=1,
                       multiple_responses=True, linked_form_id=paper_form.id,
                       settings={'num_reviews_required': 1, 'review_each_version': True})
    db.session.add(review_form)
    db.session.flush()
    _translated(review_form.id, 'Review', 'Évaluation')
    _questions(review_form, 'review', 'Review', 'Évaluation', REVIEW_QUESTIONS)
    return paper_form, review_form, questions


def _notify_editors(paper_form, review_form):
    """Admins and review managers are emailed when a paper is submitted,
    and review managers when a review is."""
    paper_form.settings = dict(paper_form.settings or {},
                               notify_roles_on_submit=['admin', 'review-manager'])
    review_form.settings = dict(review_form.settings or {},
                                notify_roles_on_submit=['review-manager'])


def _decision_options(paper_form):
    """The paper form offers JAISD's four decisions, and a submitted paper is
    locked until a revision decision or acceptance reopens it."""
    paper_form.settings = dict(paper_form.settings or {}, decision_options=[
        option('ACCEPTED', notify=True, final=True),
        option('ACCEPT_W_REVISION', notify=True),
        option('REJECT_W_ENCOURAGEMENT', notify=True),
        option('REJECTED', notify=True, final=True)],
        lock_until_revision=['ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'ACCEPTED'])


def _add_question(form, spec):
    """Add the question `spec` (a PAPER_QUESTIONS or REVIEW_QUESTIONS entry)
    to the form's first section if the form doesn't have it."""
    key, qtype, en, fr, _, settings = spec
    if any(q.key == key for q in form.questions):
        return
    question = FormQuestion(form.id, form.sections[0].id, len(form.questions) + 1, qtype,
                            key=key, settings=settings, tag_expression=PAPER_VISIBILITY.get(key))
    db.session.add(question)
    db.session.flush()
    db.session.add(FormQuestionTranslation(question.id, 'en', en))
    db.session.add(FormQuestionTranslation(question.id, 'fr', fr))
    db.session.flush()
    db.session.expire(form, ['questions'])


def _paper_files(paper_form):
    """The paper form's file questions, keyword rule and Overleaf links, in
    PAPER_QUESTIONS order, also on a journal seeded before they existed (its
    letter to reviewers was a text box)."""
    specs = {spec[0]: spec for spec in PAPER_QUESTIONS}
    for spec in PAPER_QUESTIONS[3:]:
        _add_question(paper_form, spec)
    for question in paper_form.questions:
        if question.key not in specs:
            continue
        key, qtype, en, fr, _, settings = specs[question.key]
        question.order = PAPER_QUESTIONS.index(specs[key]) + 1
        if settings:
            question.type = qtype
            question.settings = dict(settings)
            question.tag_expression = PAPER_VISIBILITY.get(key)
            question.is_required = True
            for translation in question.translations:
                translation.headline = en if translation.language == 'en' else fr
        if key == 'keywords':
            for translation in question.translations:
                description, message = KEYWORDS_RULE.get(translation.language, KEYWORDS_RULE['en'])
                translation.description = description
                translation.validation_regex = KEYWORDS_PATTERN
                translation.validation_text = message
    for translation in paper_form.sections[0].translations:
        translation.description = PAPER_SECTION_TEXT.get(translation.language, PAPER_SECTION_TEXT['en'])
    db.session.flush()


def _limit_score(review_form):
    """The score is a whole number from 1 to 5, also on a journal seeded
    before the limits were added."""
    score_settings = REVIEW_QUESTIONS[0][5]
    for question in review_form.questions:
        if question.key == 'score':
            question.settings = dict(question.settings or {}, **score_settings)


def _share_review_comments(review_form):
    """Add the shared Comments for the author question to the review form if
    it is missing."""
    _add_question(review_form, REVIEW_QUESTIONS[-1])


def _set_answers(response, questions, values):
    existing = {a.question_id: a for a in response.answers if a.is_active}
    for key, value in values.items():
        answer = existing.get(questions[key].id)
        if answer is None:
            db.session.add(FormAnswer(response.id, questions[key].id, value))
        else:
            answer.value = value
    db.session.flush()
    # New answers were added by foreign key, not through the relationship.
    db.session.expire(response, ['answers'])


def _paper(paper_form, questions, author, submissions, now):
    """One paper: a response with one stored version per submission, or a
    draft when there are no submissions."""
    response = FormResponse(paper_form.id, author.id)
    db.session.add(response)
    db.session.flush()

    if not submissions:
        _set_answers(response, questions, DRAFT_ANSWERS)
        response.started_timestamp = now - timedelta(days=1)
        return response

    response.started_timestamp = now - timedelta(days=submissions[0][0] + 2)
    for days_ago, values in submissions:
        _set_answers(response, questions, values)
        response.is_submitted = True
        response.submitted_timestamp = now - timedelta(days=days_ago)
        record_version(response, response.submitted_timestamp)
        db.session.flush()
    return response


def _review(review_form, reviewer, paper, version, days_ago, score, comments, now):
    """A review of one version of `paper`: submitted when `days_ago` is given,
    otherwise assigned and possibly started."""
    review = FormResponse(review_form.id, reviewer.id, linked_response_id=paper.id,
                          linked_response_version=version)
    db.session.add(review)
    db.session.flush()
    questions = {q.key: q for q in review_form.questions}
    author_comments = AUTHOR_COMMENTS if days_ago is not None else None
    for key, value in (('score', score), ('comments', comments), (AUTHOR_COMMENTS_KEY, author_comments)):
        if value is not None and key in questions:
            db.session.add(FormAnswer(review.id, questions[key].id, str(value)))
    db.session.flush()
    if days_ago is not None:
        review.is_submitted = True
        review.submitted_timestamp = now - timedelta(days=days_ago)
        record_version(review, review.submitted_timestamp)
    return review


def _reset(event):
    form_ids = [f.id for f in Form.query.filter_by(event_id=event.id)]
    if form_ids:
        responses = FormResponse.query.filter(FormResponse.form_id.in_(form_ids)).all()
        # Reviews link to the papers they cover, so they go first.
        for response in sorted(responses, key=lambda r: r.linked_response_id is None):
            db.session.delete(response)
            db.session.flush()
    Outcome.query.filter_by(event_id=event.id).delete()
    db.session.flush()


def _title(answers, questions):
    title_id = questions[REVIEW_IDENTIFIER_KEY].id
    return next((a['value'] for a in answers if a['question_id'] == title_id), '(no title)')


def _print_summary(event, paper_form, questions):
    click.echo('')
    click.echo("Journal '{}' (event id {}): http://localhost:8080/{}".format(EVENT_KEY, event.id, EVENT_KEY))
    click.echo('')
    click.echo('Accounts (password: BAOBAB_TEST_PASSWORD)')
    for role, (email, first, last) in ACCOUNTS.items():
        click.echo('  {:<9} {:<28} {} {}'.format(role, email, first, last))

    click.echo('')
    click.echo('Papers')
    responses = (FormResponse.query.filter_by(form_id=paper_form.id)
                 .order_by(FormResponse.user_id, FormResponse.id).all())
    for response in responses:
        outcome = OutcomeRepository.get_latest_for_response(response.id)
        state = 'submitted' if response.is_submitted else ('withdrawn' if response.is_withdrawn else 'draft')
        click.echo('  response {} by {} - {}, version {}, decision: {}'.format(
            response.id, response.user.email, state, response.version,
            outcome.status.name if outcome else 'none'))
        versions = (FormResponseVersion.query.filter_by(form_response_id=response.id)
                    .order_by(FormResponseVersion.version).all())
        for version in versions:
            click.echo('      v{}  {}  {}'.format(
                version.version, version.submitted_timestamp.strftime('%Y-%m-%d'),
                _title(version.answers, questions)))
        reviews = (FormResponse.query.filter_by(linked_response_id=response.id)
                   .order_by(FormResponse.linked_response_version, FormResponse.id).all())
        for review in reviews:
            click.echo('      review of v{} by {} - {}'.format(
                review.linked_response_version, review.user.email,
                'submitted' if review.is_submitted else 'not submitted'))


@app.cli.command('seed-jaisd-demo')
@click.option('--org-domain', default='localhost', show_default=True,
              help='Domain of the organisation to seed (the dev site is served as localhost).')
@click.option('--reset', is_flag=True,
              help="Delete the journal's papers, reviews and decisions before seeding.")
def seed_jaisd_demo(org_domain, reset):
    """Create the JAISD demo journal, or print its current state."""
    password = os.environ.get('BAOBAB_TEST_PASSWORD')
    if not password:
        raise click.ClickException('Set BAOBAB_TEST_PASSWORD to the password for the seeded accounts.')

    org = Organisation.query.filter_by(domain=org_domain).first()
    if org is None:
        raise click.ClickException('No organisation with domain {!r}. Run `flask db upgrade` first.'.format(org_domain))

    users = {role: _user(org.id, role, password) for role in ACCOUNTS}
    event = _event(org.id)
    paper_form, review_form, questions = _forms(event, users['editor'])
    _notify_editors(paper_form, review_form)
    _decision_options(paper_form)
    _share_review_comments(review_form)
    _limit_score(review_form)
    _paper_files(paper_form)

    # A role the system doesn't check for grants nothing, so none is left on
    # the demo journal.
    EventRole.query.filter(EventRole.event_id == event.id,
                           ~EventRole.role.in_(EVENT_ROLES)).delete(synchronize_session=False)
    _role(event, users['editor'], 'admin')
    _role(event, users['subeditor'], 'review-manager')
    _role(event, users['reviewer'], 'reviewer')
    _role(event, users['reviewer2'], 'reviewer')

    if reset:
        _reset(event)

    now = datetime.now()
    for role, (decision, papers) in PAPERS.items():
        author = users[role]
        if FormResponse.query.filter_by(form_id=paper_form.id, user_id=author.id).first():
            continue
        first_paper = None
        for index, submissions in enumerate(papers):
            paper = _paper(paper_form, questions, author, submissions, now)
            first_paper = first_paper or paper
            for reviewer, version, days_ago, score, comments in REVIEWS.get((role, index), []):
                _review(review_form, users[reviewer], paper, version, days_ago, score, comments, now)
        if decision is not None:
            outcome = Outcome(event.id, author.id, decision, users['editor'].id)
            outcome.timestamp = now - timedelta(days=1)
            # The decision is on the author's paper (the first one, for an
            # author with several).
            db.session.flush()
            outcome.link_response(first_paper)
            db.session.add(outcome)

    db.session.commit()
    _print_summary(event, paper_form, questions)
