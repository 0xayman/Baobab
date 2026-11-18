---
subject: {% if submission.is_resubmission %}Version {{ submission.version }} submitted{% else %}New submission{% endif %}: {{ submission.form_name }}, {{ event.name }}
---
Dear {{ recipient.salutation }},

{{ submission.submitter.name }} has submitted {% if submission.is_resubmission %}version {{ submission.version }} of their response{% else %}a response{% endif %} to {{ submission.form_name }} for {{ event.name }}.
{% if submission.title %}
**{{ submission.title }}**
{% endif %}
{% button "Open the submission", submission.url %}

Kind regards,
{{ organisation.system_name }}
