# Mindmap — 03: Functional Specification (AI Conversation)

> Raw brainstorming conversation. Source for ADR-0006, ADR-0007, ADR-0008 and the distilled [functional spec](../spec/functional-spec.md).

---

Oui. Et avec cette précision, je simplifierais l'identification : si les deux enfants voient les tâches de tout le monde, un détecteur de mouvement peut suffire pour réveiller l'écran, mais pas pour déterminer qui a le droit de cocher quelle tâche.

Le système d'autorisation doit venir d'une autre logique.

## Spec fonctionnelle — écran familial

### 1. Écran

Écran tactile horizontal, idéalement 10–13", divisé verticalement en deux zones :

```
┌─────────────────────────────────────────────────────┐
│                                                     │
│       👧 ENFANT 1             👦 ENFANT 2           │
│                                                     │
│  ☐ Se brosser les dents      ☐ Ranger la chambre   │
│                                                     │
│  ☐ S'habiller                ☐ Faire le sac        │
│                                                     │
│  ✓ Faire le lit              ☐ Nourrir le chien    │
│                                                     │
│  💰 24 coins                 💰 18 coins            │
│                                                     │
└─────────────────────────────────────────────────────┘
```

Toutes les tâches sont visibles par les deux enfants.

Il n'y a donc pas besoin de savoir automatiquement qui est devant l'écran pour afficher le contenu.

### 2. Permissions

Chaque tâche possède un ou plusieurs utilisateurs autorisés.

Par défaut :

```
Tâche enfant 1
→ enfant 1 ✅
→ enfant 2 ❌
→ parents ✅

Tâche enfant 2
→ enfant 1 ❌
→ enfant 2 ✅
→ parents ✅
```

Et éventuellement :

```
Tâche familiale
→ enfant 1 ✅
→ enfant 2 ✅
→ parents ✅
```

**Très important**

La permission est vérifiée côté serveur, pas uniquement dans l'interface.

Donc même si un enfant trouve un moyen de toucher une autre zone :

```
Enfant 2
   ↓
touche "Faire le lit" enfant 1
   ↓
serveur
   ↓
❌ permission refusée
```

Il ne gagne donc aucun coin.

### 3. Comment savoir qui vient de toucher ?

C'est ici que je te conseillerais de ne pas chercher à identifier automatiquement l'enfant au départ.

Le détecteur de mouvement sert uniquement à :

```
présence détectée → réveiller l'écran
```

**Option — zone spatiale**

Si les enfants ont chacun leur côté de l'écran, on peut éventuellement considérer que :

- toucher une tâche dans la colonne enfant 1 = enfant 1
- toucher une tâche dans la colonne enfant 2 = enfant 2

Dans ce cas, pas besoin de détecter qui est devant l'écran.

Le serveur connaît simplement :

```
zone gauche → enfant 1
zone droite → enfant 2
```

Donc :

```
Emma touche sa tâche
       ↓
zone enfant 1
       ↓
serveur
       ↓
enfant 1 autorisé
       ↓
✓ +1 coin
```

Si Lucas touche une tâche d'Emma :

```
Lucas touche zone enfant 1
       ↓
serveur
       ↓
❌ pas autorisé
```

### 4. Détecteur de mouvement : oui, il suffit

Pour réveiller l'écran, oui.

Je prendrais un capteur de présence/mouvement simple, idéalement un PIR dans un premier prototype.

Le comportement :

```
Écran allumé
       ↓
aucune présence pendant 30–60 s
       ↓
écran noir
       ↓
PIR détecte un mouvement
       ↓
écran ON
       ↓
interface déjà chargée
```

Pour ton usage, je commencerais même par un PIR, parce que c'est beaucoup plus simple et peu coûteux.

Donc oui : **PIR = suffisant pour V1.**

### 5. Récompenses

Chaque validation crée une transaction.

Exemple :

```
Emma
Tâche : Brosser les dents
Date : 25/08/2026
Récompense : +1 coin
Statut : complétée
```

Le serveur vérifie :

1. La tâche existe.
2. Elle appartient à la journée actuelle.
3. L'enfant est autorisé.
4. Elle n'a pas déjà été complétée.
5. La récompense n'a pas déjà été attribuée.

Puis :

```
✓ tâche terminée
💰 Emma : +1
```

Le système doit être **idempotent** : même si l'écran envoie deux fois la même commande à cause d'un problème réseau, Emma ne reçoit qu'un seul coin.

### 6. Google Calendar

Google Calendar reste l'outil des parents.

Les parents créent/modifient les tâches dans Calendar.

Ton serveur récupère :

- titre ;
- date ;
- heure ;
- récurrence ;
- enfant concerné ;
- éventuellement nombre de coins.

Je recommande fortement de ne **pas** modifier l'événement Google Calendar lorsque l'enfant coche une tâche.

```
Google Calendar dit :
« Cette tâche existe. »

Ton système dit :
« Cette occurrence a été accomplie par Emma à 07:42 et lui a rapporté 1 coin. »
```

### 7. Administration téléphone

Les parents peuvent gérer depuis leur téléphone/navigateur :

- enfants ;
- permissions ;
- récompense de chaque tâche ;
- nombre de coins ;
- historique ;
- récompenses disponibles ;
- validation des récompenses ;
- paramètres de l'écran ;
- délai avant extinction ;
- luminosité ;
- etc.

Mais les tâches quotidiennes restent gérées dans Google Calendar.

C'est une séparation très propre.

### 8. Architecture technique cible

```
                 GOOGLE CALENDAR
                       │
                 Google Calendar API
                       │
                       ▼
              ┌──────────────────┐
              │     SERVEUR      │
              │                  │
              │ • tâches         │
              │ • permissions    │
              │ • coins          │
              │ • historique     │
              │ • récompenses    │
              └────────┬─────────┘
                       │
             ┌─────────┴─────────┐
             │                   │
             ▼                   ▼
       📱 TÉLÉPHONE          📺 ÉCRAN
       parents              tactile
                              │
                           ┌──┴──┐
                           │ PIR │
                           └─────┘
```

### 9. Et pour le matériel

V1 :

- écran tactile 10–13" ;
- Raspberry Pi ;
- PIR ;
- Wi-Fi ;
- alimentation.

Je ne mettrais pas de caméra.

Et je ne chercherais pas à identifier automatiquement les enfants tant que tu n'en as pas besoin.

### La règle fondamentale

> L'écran est public, les tâches sont visibles par tous, mais l'action de validation est authentifiée et autorisée individuellement.

C'est beaucoup plus robuste que d'essayer de savoir en permanence « qui est physiquement devant l'écran ? ».

Et oui : pour le réveil, un simple détecteur PIR suffit très probablement pour ton besoin.
