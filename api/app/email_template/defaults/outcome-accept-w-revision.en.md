---
subject: Your submission to {{ event.name }} has been accepted with minor revision
---
Dear {{ recipient.salutation }},

Your submission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} to {{ event.name }} has been accepted with minor revision. Please revise it and submit the new version.
{% if paper and paper.decision %}
Decision: **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "View your submissions", paper.url %}
{% endif %}
Kind regards,
The {{ event.name }} organisers
