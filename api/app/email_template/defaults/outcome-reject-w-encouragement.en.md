---
subject: Your submission to {{ event.name }}
---
Dear {{ recipient.salutation }},

Your submission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} to {{ event.name }} has not been accepted in its current form. We encourage you to revise it and submit it again.
{% if paper and paper.decision %}
Decision: **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "View your submissions", paper.url %}
{% endif %}
Kind regards,
The {{ event.name }} organisers
