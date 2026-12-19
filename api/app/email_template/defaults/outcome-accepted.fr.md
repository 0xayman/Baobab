---
subject: Votre soumission à {{ event.name }} a été acceptée
---
Madame / Monsieur {{ recipient.lastname }},

Nous avons le plaisir de vous informer que votre soumission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} à {{ event.name }} a été acceptée.
{% if paper and paper.decision %}
Décision : **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "Voir vos soumissions", paper.url %}
{% endif %}
Cordialement,
Les organisateurs de {{ event.name }}
