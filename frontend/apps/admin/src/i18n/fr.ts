// Admin's French texts — the reference catalog (ADR-0051). `en.ts` and `de.ts` must have exactly
// these keys, or `tsc` fails. Keys name a meaning, not a sentence.
//
// Migrated so far: the language setting and the database-update banner. The rest of Admin is still written in French in
// the components and moves here one tab per PR (ADR-0051, step 3).

export const fr = {
  language: {
    title: 'Langue',
    help: "La langue du kiosque et d'Admin, pour toute la maison. Les tâches, devoirs et prénoms restent tels quels. Le kiosque la prend en compte en moins d'une minute.",
    save: 'Enregistrer',
    saving: 'Enregistrement…',
    saved: 'Enregistré.',
    failed: "Ça n'a pas marché — réessaie.",
    partial: 'Pour l’instant, seuls le haut du kiosque et ses ⚙️ Connexions sont traduits ; le reste suit.',
  },
  database: {
    title: 'La base de données doit être mise à jour',
    why: {
      one: "Une nouvelle version (installée par Watchtower) a ajouté {count} colonne à la base. Tant qu'elle manque, ce qui l'utilise renvoie une erreur — sur le kiosque comme ici.",
      other: "Une nouvelle version (installée par Watchtower) a ajouté {count} colonnes à la base. Tant qu'elles manquent, ce qui les utilise renvoie une erreur — sur le kiosque comme ici.",
    },
    safe: "Sans risque : seules des colonnes sont ajoutées, rien n'est supprimé ni modifié, et relancer ne fait rien de plus. Le kiosque propose les mêmes boutons.",
    applyOne: 'Ajouter',
    applyAll: { one: 'Mettre à jour la base', other: 'Tout ajouter ({count})' },
    working: 'Mise à jour…',
    failed: "La mise à jour a échoué — regarde les logs du conteneur kids-tada-backend.",
    manualTitle: 'Intervention manuelle nécessaire :',
    manualGuide: 'Comment faire (ADR-0025)',
  },
}
