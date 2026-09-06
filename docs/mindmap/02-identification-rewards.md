# Mindmap — 02: Child Identification & Rewards (AI Conversation)

> Raw brainstorming conversation. Source for ADR-0005, ADR-0006, ADR-0007.

---

Oui — et je pense que la détection de l'enfant + le système de récompense doivent être conçus ensemble. Ça peut devenir beaucoup plus intéressant qu'un simple écran de tâches.

## 1. Comment savoir quel enfant est devant l'écran ?

Il y a plusieurs possibilités, mais je ne miserais pas uniquement sur un détecteur de mouvement.

### Option que je privilégierais : détection par proximité + identification

Tu peux avoir plusieurs niveaux :

**Niveau 1 — le plus simple :**

- chaque enfant a un petit badge/téléphone/bracelet ;
- le système détecte quel appareil est à proximité ;
- l'écran affiche son profil.

Par exemple :

```
Enfant 1 arrive
      ↓
détection de son badge
      ↓
"Emma est devant l'écran"
      ↓
affichage des tâches d'Emma
```

## 2. Mais il y a une autre possibilité très intéressante

Si les enfants ont des habitudes très différentes, on peut utiliser une caméra uniquement pour identifier la personne, avec traitement local.

Mais personnellement, pour un écran familial, je commencerais sans reconnaissance faciale. C'est plus complexe, et il y a des questions de confidentialité que tu peux éviter avec d'autres approches.

## 3. Ton système de récompense : oui, absolument

Et là je pense qu'il faut le considérer comme une monnaie virtuelle de la famille.

Par exemple :

💰 1 tâche terminée = +1 coin

Emma voit :

```
              👧 Emma

         💰 27 coins

────────────────────────

🌅 CE MATIN

🪥 Brosser les dents       ○
👕 S'habiller              ○
🛏️ Faire son lit           ○
🎒 Préparer son sac        ○

        0 / 4 terminées
```

Elle termine une tâche :

```
              🎉

        +1 COIN

       💰 28 coins
```

Puis la tâche devient :

```
✓ 🪥 Brosser les dents
```

## 4. Et surtout : l'enfant ne peut pas se donner lui-même de l'argent

Je ferais une distinction très stricte :

```
Google Calendar
      │
      │ définit
      ▼
   TÂCHE
      │
      │ enfant la termine
      ▼
TON SERVEUR
      │
      ├── marque la tâche comme terminée
      │
      └── ajoute +1 coin
```

Le nombre de coins ne serait pas stocké dans Google Calendar.

Il serait stocké dans ta propre base de données.

Donc :

```
Emma
├── coins : 28
├── tâches terminées aujourd'hui : 4
└── historique
    ├── 08:02 +1
    ├── 08:14 +1
    ├── 08:27 +1
    └── 18:42 +1
```

Et surtout, une tâche ne peut rapporter qu'une seule fois.

Sinon un enfant pourrait faire :

```
appuyer → +1
annuler → +1
appuyer → +1
```

Le serveur doit donc avoir une règle du genre :

> Cette occurrence précise de cette tâche a déjà été récompensée.

## 5. Google Calendar reste le système des parents

Je garderais exactement l'idée que nous avons définie précédemment.

Les parents utilisent Google Calendar.

Par exemple :

```
Calendrier Emma
07:30  🪥 Brosser les dents
07:40  👕 S'habiller
07:50  🛏️ Faire son lit
08:00  🎒 Préparer le sac
```

Ton système récupère les événements via l'API Google Calendar. L'API permet notamment de récupérer les occurrences individuelles des événements récurrents, ce qui est important ici.

Je mettrais aussi dans les événements Google une propriété permettant d'identifier le type de tâche, par exemple :

```
child = emma
reward = 1
category = morning
```

## 6. Le point qui me paraît encore plus intéressant : les récompenses

Tu peux ensuite construire une vraie petite économie familiale.

Par exemple :

| Récompense | Prix |
|------------|------|
| 🍦 Glace | 5 coins |
| 🎮 30 min de jeu | 10 coins |
| 🎬 Choisir le film | 15 coins |
| 🍕 Choisir le dîner | 20 coins |
| 🎁 Petite récompense | 30 coins |
| 🎢 Activité spéciale | 100 coins |

Et les parents gèrent les récompenses depuis leur téléphone.

L'enfant voit uniquement :

```
💰 28 coins

🎁 Récompenses

🍦 Glace              5
🎮 30 min de jeu     10
🎬 Choisir le film   15
```

S'il veut utiliser ses coins :

```
🎮 30 min de jeu — 10 coins
```

Il appuie.

Mais plutôt que de lui donner immédiatement la récompense, je ferais :

```
Demande envoyée aux parents ✓

💰 18 coins disponibles
```

Et les parents approuvent depuis leur téléphone.

Ça évite que l'écran devienne lui-même une autorité incontrôlable.

## 7. Et là, ton téléphone devient vraiment le centre de contrôle

Je vois maintenant ton système comme 4 couches :

```
              👩 👨
           PARENTS
              │
     ┌────────▼────────┐
     │ Google Calendar │
     │ tâches / horaires│
     └────────┬────────┘
              │
              ▼
     ┌─────────────────┐
     │ TON SERVEUR     │
     │                 │
     │ enfants         │
     │ tâches          │
     │ récompenses     │
     │ historique      │
     │ permissions     │
     └────────┬────────┘
              │
       ┌──────┴──────┐
       ▼             ▼
    📺 Écran       📱 Parents
    enfant         administration
```

Et le serveur peut synchroniser les changements de Google Calendar plutôt que de devoir constamment tout recharger ; l'API fournit notamment des syncToken pour récupérer les changements depuis une synchronisation précédente.

## 8. Pour l'identification, je ferais finalement ceci

**Version 1 :**

- capteur mmWave/PIR → détecte qu'une personne arrive ;
- écran se réveille ;
- écran affiche « Qui es-tu ? » avec deux gros boutons :

```
┌───────────────────────────┐
│       Qui es-tu ?         │
│                           │
│   👧 EMMA    👦 LUCAS     │
└───────────────────────────┘
```

L'enfant touche son prénom.

Ça te permet de construire le prototype très rapidement.

Et plus tard, on pourra faire :

```
Présence détectée → identification automatique → tâches de l'enfant → +1 coin lorsqu'une tâche est validée.
```

C'est, à mon avis, une très bonne architecture pour ton idée.
