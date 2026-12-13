// The kiosk's French texts — the reference catalog (ADR-0051). `en.ts` and `de.ts` must have
// exactly these keys, or `tsc` fails. Keys name a meaning, not a sentence.
//
// Migrated so far: the top bar and the ⚙️ Connexions dialog. The rest of the kiosk is still
// written in French in the components (ADR-0051, step 2).

export const fr = {
  topbar: {
    familyPot: 'Cagnotte familiale',
    today: "aujourd'hui",
    refresh: 'Rafraîchir',
    refreshHint: 'Rafraîchir la page — utile après une mise à jour',
    sleep: 'Dodo',
    sleepHint: "Écran noir — touche n'importe où sur l'écran pour revenir au kiosque",
    sleepHintFully: "Éteint l'écran — le bouton marche (ou la détection de mouvement) le rallume",
    sleepWake: "Touche n'importe où pour revenir au kiosque",
    networkIssue: 'Problème réseau',
  },
  connections: {
    button: 'Connexions (parents)',
    title: 'Connexions',
    parentsOnly: 'Réservé aux parents',
    close: 'Fermer',
    steam: {
      asking: 'Demande à Steam…',
      scan: "Scanne avec l'application Steam du parent, puis valide.",
      connected: "Connecté ! Valable jusqu'au {date}.",
      refused: "Refusé : seul un compte parent de la famille Steam peut connecter Kids-TaDa. Rien n'a changé.",
      qrExpired: 'Le QR code a expiré. Recommence.',
      steamSilent: 'Steam ne répond pas. Réessaie plus tard.',
      moduleSilent: 'Le module Steam ne répond pas. Réessaie plus tard.',
      ok: "✅ Steam est connecté jusqu'au {date}.",
      expiring: '⚠️ La connexion Steam se termine le {date} : renouvelle-la bientôt.',
      expired: "⚠️ La connexion Steam a expiré : les récompenses Steam attendent qu'un parent les accorde.",
      unreachable: '⚠️ Le module Steam ne répond pas.',
      qrAlt: 'QR code de connexion Steam',
      reconnect: 'Se reconnecter (QR code)',
      showQr: 'Afficher le QR code',
      howTo: "Dans l'application Steam du téléphone (compte parent) : onglet Steam Guard (le bouclier) → scanner un QR code → Se connecter.",
    },
    familyLink: {
      ok: '✅ Family Link est connecté.',
      expired: "⚠️ La connexion Family Link a expiré : les récompenses Family Link attendent qu'un parent les accorde.",
      unreachable: '⚠️ Le module Family Link ne répond pas.',
      howToRenew: 'Comment la renouveler ?',
      stepsTitle: "À faire sur l'ordinateur (Windows, environ 2 minutes) :",
      step1: 'Fermer Edge, puis le relancer en mode export (commande dans le guide).',
      step2: 'Se connecter à familylink.google.com avec le compte parent.',
      step3: 'Exporter le cookie :',
      step4: "L'envoyer au NAS (commande dans le guide), puis supprimer le fichier.",
      guideQr: 'Scanne pour ouvrir le guide pas à pas sur ton téléphone (dépôt GitHub de Kids-TaDa).',
      desktopOnly: "Ça ne peut pas se faire depuis un téléphone : Google ne donne ce cookie qu'à un navigateur d'ordinateur.",
    },
  },
}
