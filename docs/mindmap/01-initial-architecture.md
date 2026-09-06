# Mindmap — 01: Initial Architecture (AI Conversation)

> Raw brainstorming conversation. Source for ADR-0001, ADR-0002, ADR-0003, ADR-0004.

---

Oui. Ça simplifie énormément l'architecture, et je pense que c'est même une meilleure direction.

L'idée serait de faire de Google Calendar la source de vérité pour les parents, et de construire une interface enfant beaucoup plus simple par-dessus.

## Architecture recommandée

```
👩 Parent              👨 Parent
   │                      │
   └──────────┬───────────┘
              │
        Google Calendar
              │
        Google Calendar API
              │
              ▼
   ┌─────────────────────┐
   │   TON SERVEUR       │
   │                     │
   │ transforme les      │
   │ événements Google   │
   │ en tâches enfant    │
   └──────────┬──────────┘
              │
        Wi-Fi / réseau
              │
              ▼
   ┌─────────────────────┐
   │   ÉCRAN ENFANT      │
   │                     │
   │  🪥 Brosser dents   │
   │  👕 S'habiller      │
   │  🎒 Sac             │
   │                     │
   │       ✓             │
   └─────────────────────┘
```

## Le point important

Les parents ne touchent jamais à l'interface d'administration de l'écran.

Ils continuent simplement à utiliser Google Calendar comme ils le font déjà.

Par exemple, dans Google Calendar :

```
Emma – 🪥 Brosser les dents
07:30–07:40
Tous les jours
```

ou :

```
Lucas – 🎒 Préparer le cartable
19:30–19:40
Du lundi au vendredi
```

Ton système récupère ces événements via l'API Google Calendar et les transforme en tâches adaptées à l'enfant.

## Et l'enfant ne modifie pas Google Calendar

C'est là que ton idée devient vraiment intéressante.

Quand Emma appuie sur :

🪥 Brosser les dents → ✓

l'écran n'envoie pas une commande "supprimer l'événement" à Google Calendar.

Il envoie simplement :

```
task_completed = true
```

à ton serveur.

Google Calendar reste intact.

Donc le lendemain, l'événement existe toujours et réapparaît automatiquement.

### Exemple

Google Calendar :

```
07:30
🪥 Brosser les dents
Répétition : tous les jours
```

Le 25 août :

```
Écran :
✓ 🪥 Brosser les dents
```

Le 26 août :

```
Écran :
○ 🪥 Brosser les dents
```

La tâche est donc un événement récurrent dans Calendar, mais son état "fait/non fait" appartient à ton système.

C'est beaucoup plus sûr.

## Il faut cependant décider comment identifier les tâches des enfants

Je ferais quelque chose de très simple.

Par exemple, les parents utilisent des calendriers Google séparés :

- 📅 Famille
- 👧 Emma
- 👦 Lucas
- 👨‍👩‍👧‍👦 Parents

Ou éventuellement un seul calendrier familial avec des couleurs.

Le système sait alors :

```
Calendar "Emma"
       ↓
toutes les tâches d'Emma
       ↓
écran d'Emma
```

C'est beaucoup plus fiable que d'essayer de deviner à partir du titre de l'événement.

## Et ton écran peut devenir extrêmement simple

Il n'a finalement besoin que de :

- un Raspberry Pi ;
- un écran tactile ;
- un capteur de présence ;
- une connexion Wi-Fi ;
- ton application web.

Le Raspberry Pi ouvre ton interface en mode kiosque.

Il demande régulièrement au serveur :

« Quelles sont les tâches actuelles ? »

Le serveur récupère les données Google Calendar et renvoie quelque chose comme :

```
07:30  🪥 Brosser les dents       ○
07:40  👕 S'habiller              ✓
07:50  🛏️ Faire son lit           ○
08:00  🎒 Préparer le sac         ○
```

L'enfant ne voit jamais Google Calendar.

## Et je ferais une synchronisation plutôt que du temps réel permanent

Il y a un détail technique important : je ne ferais pas l'écran appeler Google Calendar directement.

Je ferais :

```
Google Calendar → serveur → écran
```

Le serveur peut synchroniser les calendriers et conserver les événements nécessaires.

Cela donne plusieurs avantages :

- pas de clés/API Google sur l'écran ;
- authentification Google uniquement côté serveur ;
- l'écran peut continuer à fonctionner temporairement sans Internet ;
- tu peux gérer les droits parents/enfants ;
- tu peux ajouter des fonctions que Google Calendar ne possède pas.

Et surtout, l'écran n'a jamais les permissions nécessaires pour modifier le calendrier.

## Il y a une question intéressante concernant « terminé »

Google Calendar n'est pas vraiment conçu comme une application de tâches enfant où l'état "terminé" est central.

Donc je conserverais :

```
Google Calendar
    = QUOI + QUAND + POUR QUI

TON SYSTÈME
    = AFFICHAGE + TERMINÉ + RÉCOMPENSES + LOGIQUE ENFANT
```

C'est une séparation très propre.

Et ça signifie que si un parent modifie :

🪥 Brosser les dents → 07:45

dans Google Calendar, l'écran se met automatiquement à jour.

Si le parent supprime la tâche du calendrier, elle disparaît de l'écran.

Si le parent crée une nouvelle tâche, elle apparaît.

Les parents n'ont donc qu'une seule interface à apprendre : Google Calendar.

Je pense que c'est maintenant suffisamment précis pour passer à la conception technique.

La prochaine chose que je déterminerais est exactement comment les événements Google Calendar doivent être structurés (calendriers, récurrences, enfants, événements privés/publics, statut terminé, etc.). C'est ça qui va déterminer l'architecture de l'API et éviter de devoir refaire le système plus tard.
