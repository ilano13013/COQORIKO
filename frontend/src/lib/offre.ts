// Offre commerciale « COQORIKO pour votre site ».
// TOUT CE FICHIER EST À VALIDER PAR L'ÉDITEUR avant la mise en ligne : prix, volumes et conditions
// sont des propositions. Ne listez dans `inclus` que ce que la plateforme fait réellement.

export interface Formule {
  nom: string
  prix: string
  periode: string
  pour: string
  inclus: string[]
  enAvant?: boolean
}

export const OFFRE = {
  hebergement: 'Serveurs situés en France',
  engagement: 'Sans engagement : résiliable chaque mois.',
  mentionPrix: 'Prix hors taxes. Mise en service comprise.',
  formules: [
    {
      nom: 'Essentiel',
      prix: '19 €',
      periode: 'HT / mois',
      pour: 'Petites communes, associations, artisans',
      inclus: [
        '1 site (sous-domaines compris)',
        "Jusqu'à 5 000 recherches par mois",
        'Module de recherche et page de résultats hébergée',
        'Couleur à votre image',
        'Relevé mensuel du nombre de recherches',
      ],
    },
    {
      nom: 'Pro',
      prix: '49 €',
      periode: 'HT / mois',
      pour: 'Villes, intercommunalités, PME, établissements',
      enAvant: true,
      inclus: [
        "Jusqu'à 5 sites",
        "Jusqu'à 30 000 recherches par mois",
        'Module de recherche et page de résultats hébergée',
        'Exploration prioritaire de vos pages sur demande',
        'Aide à l’installation',
      ],
    },
    {
      nom: 'Sur mesure',
      prix: 'Sur devis',
      periode: '',
      pour: 'Départements, régions, grands comptes',
      inclus: [
        'Nombre de sites et volume de recherches adaptés',
        'Serveur dédié possible',
        'Accompagnement personnalisé',
      ],
    },
  ] as Formule[],
}
