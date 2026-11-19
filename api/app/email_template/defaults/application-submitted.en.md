---
subject: {% if response.is_resubmission %}Version {{ response.version }} of your submission to {{ event.name }}{% elsif event.type == "call" %}Your response to the {{ event.name }}{% else %}Your application for {{ event.name }}{% endif %}
---
Dear {{ recipient.salutation }},

{% if response.is_resubmission %}Thank you for submitting version {{ response.version }}{% if response.title %} of "{{ response.title }}"{% endif %} to {{ event.name }}. We have received your revised submission and will get back to you as soon as possible. Included below is a copy of this version.{% else %}{% if event.type == "call" %}Thank you for responding to the {{ event.name }}.{% else %}Thank you for applying to {{ event.description }}.{% endif %} Your application is being reviewed by our committee and we will get back to you as soon as possible. Included below is a copy of your responses.{% endif %}
{% for section in response.sections %}
### {{ section.name }}
{% for item in section.answers %}
**{{ item.question }}**
{{ item.answer }}
{% endfor %}
{% endfor %}
Kind regards,
The {{ event.name }} team
