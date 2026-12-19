---
subject: Your submission to {{ event.name }} has been accepted
---
Dear {{ recipient.salutation }},

We are pleased to tell you that your submission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} to {{ event.name }} has been accepted.
{% if paper and paper.decision %}
Decision: **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "View your submissions", paper.url %}
{% endif %}
Kind regards,
The {{ event.name }} organisers
