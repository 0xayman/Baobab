---
subject: {% if submission.is_resubmission %}Version {{ submission.version }} soumise{% else %}Nouvelle soumission{% endif %} : {{ submission.form_name }}, {{ event.name }}
---
Madame / Monsieur {{ recipient.lastname }},

{{ submission.submitter.name }} a soumis {% if submission.is_resubmission %}la version {{ submission.version }} de sa réponse{% else %}une réponse{% endif %} au formulaire {{ submission.form_name }} pour {{ event.name }}.
{% if submission.title %}
**{{ submission.title }}**
{% endif %}
{% button "Ouvrir la soumission", submission.url %}

Cordialement,
{{ organisation.system_name }}
