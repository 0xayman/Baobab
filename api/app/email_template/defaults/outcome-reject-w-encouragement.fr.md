---
subject: Votre soumission à {{ event.name }}
---
Madame / Monsieur {{ recipient.lastname }},

Votre soumission{% if paper and paper.title %}, **{{ paper.title }}**,{% endif %} à {{ event.name }} n'a pas été acceptée dans sa forme actuelle. Nous vous encourageons à la réviser et à la soumettre de nouveau.
{% if paper and paper.decision %}
Décision : **{{ paper.decision }}**
{% endif %}
{% if paper %}
{% button "Voir vos soumissions", paper.url %}
{% endif %}
Cordialement,
Les organisateurs de {{ event.name }}
