---
subject: {% if response.is_resubmission %}Version {{ response.version }} de votre soumission à {{ event.name }}{% else %}Votre demande pour {{ event.name }}{% endif %}
---
Madame / Monsieur {{ recipient.lastname }},

{% if response.is_resubmission %}Merci d’avoir soumis la version {{ response.version }}{% if response.title %} de « {{ response.title }} »{% endif %} à {{ event.name }}. Nous avons bien reçu votre soumission révisée et vous répondrons dès que possible. Vous trouverez ci-dessous une copie de cette version.{% else %}Merci d’avoir soumis votre demande de participation à {% if event.type == "call" %}{{ event.name }}{% else %}{{ event.description }}{% endif %}. Votre demande sera examinée par notre comité et nous vous répondrons dès que possible. Vous trouverez ci-dessous une copie de vos réponses.{% endif %}
{% for section in response.sections %}
### {{ section.name }}
{% for item in section.answers %}
**{{ item.question }}**
{{ item.answer }}
{% endfor %}
{% endfor %}
Cordialement,
L’équipe de {{ event.name }}
