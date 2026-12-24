// The frequently asked questions, shown on the kiosk (« Aide ») and in Admin (ADR-0074). French is the
// reference; `en.ts` and `de.ts` must have the same questions, or the build fails. Keep the answers
// true: when a change makes one wrong, correct it here in the same pull request.
// A blank line (\n\n) starts a new paragraph.

const fr = {
  passwords: {
    title: '🔒 Mes mots de passe',
    items: {
      where: {
        q: 'Où sont gardés mes mots de passe ?',
        a: 'Sur ton NAS, chez toi, et nulle part ailleurs. La clé Giphy et les identifiants de l’école sont chiffrés, comme les connexions à Google, Steam et Microsoft. Tu les tapes une fois dans Admin ; Kids-TaDa les essaie, puis les garde.',
      },
      stolen: {
        q: 'Et si on vole le fichier de la base de données ?',
        a: 'Tes mots de passe restent illisibles. La clé qui les ouvre est dans un autre dossier (« secrets »), et pas dans une copie de la base.\n\nLe reste se lit : tâches, pièces, devoirs, notes. Garde donc tes sauvegardes à l’abri, et la clé ailleurs que la base.',
      },
      nas: {
        q: 'Et si on vole tout le NAS ?',
        a: 'Alors tout peut être lu : Kids-TaDa redémarre seul après une coupure de courant, donc la clé est forcément sur le NAS.\n\nUn volume chiffré protège si on ne vole que les disques. Sur Synology, ça se choisit à la création du volume. Contre le vol du NAS entier, il faut en plus garder la clé du volume sur un deuxième NAS.',
      },
      plain: {
        q: 'Qu’est-ce qui n’est pas chiffré ?',
        a: 'La connexion à OneDrive : le programme qui la garde ne sait pas lire un fichier chiffré. Elle ouvre le OneDrive de l’enfant, rien d’autre.\n\nEt tout ce qui n’est pas un mot de passe : tâches, pièces, devoirs, notes. Les connexions à Google, Family Link, Steam et Family Safety sont chiffrées.',
      },
      see: {
        q: 'Puis-je revoir un mot de passe que j’ai tapé ?',
        a: 'Pas dans Admin : aucune page ne le montre, même à toi. Si une connexion échoue, regarde « Ça ne marche pas ? » sous son formulaire.\n\nEn dernier recours, l’administrateur du NAS peut le relire là-bas, avec une commande indiquée au même endroit. Pour la sécurité, c’est la seule façon.',
      },
      leaked: {
        q: 'Je crois que quelqu’un connaît un de mes mots de passe. Que faire ?',
        a: 'Change-le d’abord auprès du service (école, Giphy, Google…), puis dans Admin. L’ancien ne sert alors plus à rien.',
      },
    },
  },
  network: {
    title: '📶 Le réseau de la maison',
    items: {
      http: {
        q: 'Ce que je tape est-il protégé sur le Wi-Fi ?',
        a: 'Pas entièrement. Entre ton téléphone et le NAS, Kids-TaDa parle en « http », sans chiffrement. Quelqu’un déjà sur ton Wi-Fi, avec les bons outils, pourrait voir un mot de passe pendant que tu le tapes. Ensuite, il ne repasse plus par là.\n\nVers l’école ou Giphy, tout est chiffré. C’est un risque à accepter, ou à supprimer avec un tunnel (question suivante).',
      },
      tunnel: {
        q: 'Comment mieux protéger ce que je tape ?',
        a: '• Un bon mot de passe Wi-Fi, et le réseau « invités » pour les visiteurs.\n• Un tunnel chiffré comme Tailscale, sur le NAS et ton téléphone. Tu ouvres alors Admin avec l’adresse Tailscale du NAS, et tout ce qui circule est chiffré.\n• N’ouvre jamais les ports de Kids-TaDa vers internet.',
      },
      child: {
        q: 'Mon enfant peut-il ouvrir Admin ?',
        a: 'Oui, s’il est sur le Wi-Fi et connaît l’adresse, sauf si tu mets un code : Admin → Système → Réglages → « Code d’Admin ». Chaque appareil le demande une fois ; l’écran des enfants, jamais.\n\nSans code, on peut y changer des réglages ou donner des pièces, mais pas lire tes mots de passe.',
      },
      forgotten: {
        q: 'J’ai oublié le code d’Admin.',
        a: 'Désactive-le sur le NAS, en SSH, avec un compte administrateur :\n\nsudo docker exec kids-tada-backend python -m app.admin_code_off\n\nAdmin s’ouvre alors sans code, et tu peux en choisir un nouveau. Rien d’autre ne change.',
      },
      internet: {
        q: 'Peut-on y accéder depuis internet ?',
        a: 'Non, tant que tu n’ouvres pas de port sur ta box. Kids-TaDa est fait pour la maison. Pour l’utiliser dehors, prends un tunnel comme Tailscale.',
      },
    },
  },
  data: {
    title: '👨‍👩‍👧 Les données de la famille',
    items: {
      kept: {
        q: 'Que garde Kids-TaDa sur mes enfants ?',
        a: 'Leurs tâches cochées, leurs pièces, leurs récompenses et leur temps d’écran, avec les applications et les jeux utilisés (Écrans → Écran stats, où tu peux tout effacer). Avec l’école : devoirs, emploi du temps et notes. Avec le scanner et OneDrive : les noms des fichiers. La page « Base de données » montre tout, table par table.',
      },
      sent: {
        q: 'Est-ce que ça part quelque part ?',
        a: 'Seulement vers les services que tu connectes, et seulement ce qu’il leur faut : un devoir coché vers Pronote, des mots à chercher vers Giphy. Pas de publicité, pas de statistiques envoyées.',
      },
      backup: {
        q: 'Comment faire une sauvegarde ?',
        a: 'Copie les volumes Docker « kids-tada-…-data » du NAS, et le dossier « secrets » à un autre endroit. Sans la clé, tout revient sauf les mots de passe, que tu retapes dans Admin.',
      },
    },
  },
  updates: {
    title: '🔄 Les mises à jour',
    items: {
      how: {
        q: 'Comment arrivent les mises à jour ?',
        a: 'Toutes seules, si tu utilises les images toutes prêtes :\n\n1. Une amélioration est terminée sur GitHub, où vit le projet.\n2. GitHub fabrique les nouvelles images et publie une version numérotée (v1.138.0, par exemple).\n3. Sur ton NAS, un petit programme, Watchtower, regarde toutes les 5 minutes s’il y a du nouveau. Il télécharge les images changées et redémarre leurs conteneurs.\n\nCompte quelques minutes en tout. Pendant le redémarrage, l’écran peut dire que le serveur ne répond pas ; il se recharge ensuite tout seul. Tâches, pièces et réglages restent : ils sont gardés à part.',
      },
      new: {
        q: 'Quoi de neuf dans une version ?',
        a: 'Chaque version a sa page sur GitHub, avec la liste des changements. Compare son numéro à celui de ton installation : dans Admin, il est sous le menu, à côté de « kids-tada-backend » et « kids-tada-admin-ui » (sur un téléphone, touche ☰).\n\nTant que le projet est privé, GitHub demande un compte qui y a accès.',
      },
      database: {
        q: 'Pourquoi dois-je mettre à jour la base de données ?',
        a: 'Une nouvelle version a parfois besoin d’une case de plus dans la base, pour garder quelque chose de nouveau. Ce message apparaît alors sur l’écran et en haut d’Admin :',
        after: 'Touche le bouton vert : c’est fait en quelques secondes. Rien n’est effacé ni modifié, seules des cases vides sont ajoutées. En attendant, ce qui en a besoin peut afficher une erreur ; le reste marche.\n\nSi le message parle d’une intervention manuelle, suis le guide qu’il indique.',
        picture: 'Exemple du message : la base de données doit être mise à jour, avec un bouton vert',
      },
      nothing: {
        q: 'Rien de nouveau n’arrive. Pourquoi ?',
        a: '• Il n’y a pas de nouvelle version : regarde la page des versions.\n• GitHub n’a pas pu fabriquer les images : la page des fabrications montre alors une croix rouge.\n• Admin affiche « build de … » à la place d’un numéro : Kids-TaDa a été construit sur le NAS. Watchtower n’y touche pas ; pour mettre à jour, relance « git pull » puis « scripts/build-from-source.sh » sur le NAS.\n• Watchtower est arrêté, ou n’a plus accès aux images : le guide dit comment regarder.\n\nUn nouveau module ou un nouveau réglage peut aussi demander un « git pull » sur le NAS : Watchtower ne change que les images.',
      },
    },
  },
  daily: {
    title: '🏠 Au quotidien',
    items: {
      mistake: {
        q: 'Un enfant a coché une tâche par erreur.',
        a: 'Admin → Famille → Tâches : annule le clic. La pièce est reprise, et la tâche revient à l’écran.',
      },
      google: {
        q: 'Ai-je besoin d’un compte Google ?',
        a: 'Non. Les listes se créent dans Admin → Famille → Listes. Google Tasks est un choix, pour gérer les tâches de n’importe où.',
      },
      offline: {
        q: 'Est-ce que ça marche sans internet ?',
        a: 'L’écran, les listes créées dans Admin et les pièces, oui, tant que le Wi-Fi de la maison marche. L’école, les nouveaux GIF et le temps d’écran attendent le retour d’internet.',
      },
      own: {
        q: 'Mon enfant peut-il avoir son propre écran ?',
        a: 'Oui : chaque enfant a une adresse qui ne montre que lui ou elle, par exemple sur sa tablette. Elle est dans Admin → Système → Enfants, sous son prénom, avec un QR code.\n\nCe n’est pas un verrou : qui tape l’adresse d’un autre enfant voit son écran.',
      },
      orange: {
        q: 'Pourquoi ⚙️ est-il orange sur l’écran ?',
        a: 'Une connexion ne marche plus : Google, Steam, Family Link… Touche ⚙️ : chaque carte dit quoi faire, étape par étape.',
      },
      power: {
        q: 'Et après une coupure de courant ?',
        a: 'Rien à faire. Kids-TaDa redémarre avec le NAS, et l’écran se reconnecte seul.',
      },
      cost: {
        q: 'Combien ça coûte ?',
        a: 'Rien. Kids-TaDa est un projet libre : tu peux l’utiliser, le copier et l’améliorer.',
      },
    },
  },
}

export default fr
