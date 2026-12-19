---
subject: Votre soumission à {{ event.name }} a été acceptée avec révisions mineures
---
Madame / Monsieur {{ recipient.lastname }},

Votre soumission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} à {{ event.name }} a été acceptée avec révisions mineures. Merci de la réviser et de soumettre la nouvelle version.
{% if paper and paper.decision %}
Décision : **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "Voir vos soumissions", paper.url %}
{% endif %}
Cordialement,
Les organisateurs de {{ event.name }}
