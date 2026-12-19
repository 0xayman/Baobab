"""Review managers and their own papers.

A review manager who has submitted to the event they manage takes no part in
the review of their own paper: they can't read its reviews or see who its
reviewers are, assign or remove its reviewers, tag it or record its decision,
and it is left out of their review lists and figures. Another review manager
or an event admin handles it. Event admins are not restricted.

The paper's answers, versions and decision stay readable to them as its
author.
"""
from flask import g
from sqlalchemy.orm import aliased

from app import db
from app.forms.models import FormResponse
from app.forms.system import APPLICATION
from app.users.repository import UserRepository as user_repository

OWN_PAPER = ({'message': "You can't manage the review of your own submission."}, 403)


def restricted_manager(user_id, event_id):
    """Whether `user_id` is kept away from their own papers in `event_id`: a
    review manager there who is not an event admin."""
    user = user_repository.get_by_id(user_id) if user_id else None
    return bool(user and user.is_review_manager(event_id) and not user.is_event_admin(event_id))


def restricted_owner_id(event_id):
    """The caller's id when they are kept away from their own papers in
    `event_id`, else None."""
    user_id = g.current_user['id']
    return user_id if restricted_manager(user_id, event_id) else None


def is_own_paper(response, event_id):
    """Whether `response` is a paper (a response to an application form) the
    caller may not manage."""
    return (response is not None
            and response.form.form_type == APPLICATION
            and response.user_id == restricted_owner_id(event_id))


def paper_of(response):
    """The paper (application response) `response` is about: itself when it is
    one, else the first application response up its chain of linked responses.
    None when the chain reaches none."""
    for _ in range(5):
        if response is None or response.form.form_type == APPLICATION:
            return response
        response = response.linked_response
    return None


def is_review_of_own_paper(response, event_id):
    """Whether `response` is someone else's response (a review) about a paper
    the caller may not manage. Such a response is reported as not found, so
    its id tells the caller nothing."""
    return (response is not None
            and response.form.form_type != APPLICATION
            and response.user_id != g.current_user['id']
            and is_own_paper(paper_of(response.linked_response), event_id))


NOT_FOUND = ({'message': 'Response not found'}, 404)


def without_reviews_of(query, owner_id):
    """`query` over reviews (FormResponse rows with a linked response), without
    the reviews of `owner_id`'s papers. Unchanged when `owner_id` is None."""
    if owner_id is None:
        return query
    paper = aliased(FormResponse)
    own_papers = db.session.query(paper.id).filter(paper.user_id == owner_id)
    return query.filter(db.or_(FormResponse.linked_response_id.is_(None),
                               ~FormResponse.linked_response_id.in_(own_papers)))
