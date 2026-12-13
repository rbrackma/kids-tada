// Admin's French texts — the reference catalog (ADR-0051). `en.ts` and `de.ts` must have exactly
// these keys, or `tsc` fails. Keys name a meaning, not a sentence.
//
// Migrated so far: the language setting itself. The rest of Admin is still written in French in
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
}
