"""The built-in categories and the words that point to them.

These are a starting point for a French collège, written from general knowledge of
what school documents contain — not tuned on any real scan. Expect to adjust them
against your own documents with a `classify.toml` (see docs/how-to/classify-scans.md).

Two kinds of word per category:

- `strong`: the category's own name and its everyday abbreviations. Seeing one is close
  to conclusive ("mathématiques", "SVT").
- `keywords`: vocabulary that suggests the category without proving it ("équation").
  Worth a point each, so several of them together add up.

Words are written with proper French spelling; matching ignores accents, case, hyphens
and a plural -s/-x (see textnorm.py).
"""

from dataclasses import dataclass

STRONG_WEIGHT = 3.0
KEYWORD_WEIGHT = 1.0

# Languages the classifier can recognise from a page's own words (see classifier.py).
# A category's `language` must be one of these, or it could never take effect.
DETECTABLE_LANGUAGES = frozenset({"en", "es", "de"})


@dataclass(frozen=True)
class Category:
    name: str
    keywords: tuple[str, ...] = ()
    strong: tuple[str, ...] = ()
    # ISO code of the language a document for this category is written in (en, es, de).
    # Lets a page of English be recognised as English class without any keyword in it.
    language: str | None = None
    # A school course, as opposed to paperwork about school. Decides two things elsewhere: a
    # document filed under a course is worth a coin to a kiosk that pays for it, and only a
    # course's vocabulary is ever shown on a screen as a hint about what a document is about.
    course: bool = True


DEFAULT_SUBJECTS: tuple[Category, ...] = (
    Category(
        "Mathématiques",
        strong=("mathématiques", "maths", "math"),
        keywords=(
            "équation",
            "fraction",
            "géométrie",
            "théorème",
            "pythagore",
            "thalès",
            "triangle",
            "périmètre",
            "aire",
            "angle",
            "proportionnalité",
            "nombres relatifs",
            "calcul littéral",
            "algèbre",
            "probabilité",
            "statistiques",
            "fonction",
            "pourcentage",
            "développer",
            "factoriser",
            "diviseur",
            "multiple",
            "cercle",
            "volume",
            "symétrie",
            "médiane",
            "moyenne arithmétique",
        ),
    ),
    Category(
        "Français",
        strong=("français", "dictée", "grammaire", "conjugaison", "orthographe"),
        keywords=(
            "rédaction",
            "poème",
            "poésie",
            "roman",
            "récit",
            "narrateur",
            "fable",
            "nature des mots",
            "complément",
            "subordonnée",
            "proposition",
            "imparfait",
            "passé simple",
            "verbe",
            "adjectif",
            "figure de style",
            "métaphore",
            "expression écrite",
            "analyse de texte",
            "lecture",
            "vocabulaire",
        ),
    ),
    Category(
        "Histoire-Géographie",
        strong=("histoire géographie", "histoire", "géographie", "hist géo"),
        keywords=(
            "moyen âge",
            "révolution",
            "empire",
            "croisade",
            "féodal",
            "monarchie",
            "guerre",
            "chronologie",
            "frise chronologique",
            "siècle",
            "territoire",
            "démographie",
            "mondialisation",
            "urbanisation",
            "croquis",
            "population",
            "colonisation",
            "antiquité",
            "renaissance",
        ),
    ),
    Category(
        "Anglais",
        strong=("anglais", "english"),
        keywords=(
            "vocabulary",
            "grammar",
            "present simple",
            "present perfect",
            "past simple",
            "reading comprehension",
            "listening",
            "essay",
        ),
        language="en",
    ),
    Category(
        "Espagnol",
        strong=("espagnol", "español", "spanish"),
        keywords=("ejercicio", "vocabulario", "gramática"),
        language="es",
    ),
    Category(
        "Allemand",
        strong=("allemand", "deutsch"),
        keywords=("übung", "wortschatz", "grammatik"),
        language="de",
    ),
    Category(
        "Latin",
        strong=("latin",),
        keywords=("déclinaison", "ablatif", "accusatif", "génitif", "version latine", "rome"),
    ),
    Category(
        "SVT",
        strong=("svt", "sciences de la vie et de la terre", "biologie"),
        keywords=(
            "cellule",
            "écosystème",
            "géologie",
            "génétique",
            "digestion",
            "respiration",
            "volcan",
            "séisme",
            "photosynthèse",
            "adn",
            "reproduction",
            "corps humain",
            "biodiversité",
            "espèce",
            "organisme",
            "roche",
            "fossile",
        ),
    ),
    Category(
        "Physique-Chimie",
        strong=("physique chimie", "physique", "chimie"),
        keywords=(
            "atome",
            "molécule",
            "électricité",
            "circuit électrique",
            "tension",
            "intensité",
            "énergie",
            "force",
            "mélange",
            "transformation chimique",
            "ion",
            "lumière",
            "vitesse",
            "masse",
            "densité",
            "réaction chimique",
            "état de la matière",
        ),
    ),
    Category(
        "Technologie",
        strong=("technologie",),
        keywords=(
            "algorithme",
            "scratch",
            "programmation",
            "objet technique",
            "cahier des charges",
            "robot",
            "capteur",
            "microcontrôleur",
            "prototype",
        ),
    ),
    Category(
        "EPS",
        strong=("eps", "éducation physique"),
        keywords=("natation", "athlétisme", "gymnastique", "course", "sport", "endurance"),
    ),
    Category(
        "Arts plastiques",
        strong=("arts plastiques",),
        keywords=("dessin", "peinture", "perspective", "collage", "œuvre", "sculpture"),
    ),
    Category(
        "Musique",
        strong=("éducation musicale", "musique"),
        keywords=("partition", "solfège", "chant", "rythme", "instrument", "mélodie"),
    ),
    Category(
        "EMC",
        strong=("enseignement moral et civique", "emc"),
        keywords=("citoyenneté", "laïcité", "droits et devoirs", "démocratie", "égalité"),
    ),
    Category(
        "Bulletins",
        course=False,
        strong=("bulletin", "bulletin trimestriel", "bulletin scolaire", "livret scolaire"),
        keywords=(
            "conseil de classe",
            "appréciation",
            "moyenne générale",
            "relevé de notes",
            "trimestre",
            "félicitations",
            "encouragements",
            "avertissement",
        ),
    ),
    Category(
        "Administratif",
        course=False,
        strong=("cantine", "restauration scolaire", "inscription", "réinscription", "facture"),
        keywords=(
            "assurance scolaire",
            "autorisation",
            "sortie scolaire",
            "voyage scolaire",
            "réunion parents",
            "parents d'élèves",
            "carnet de correspondance",
            "attestation",
            "certificat médical",
            "calendrier scolaire",
            "circulaire",
            "rentrée",
            "fournitures",
            "photo de classe",
            "vaccination",
            "droit à l'image",
            "règlement intérieur",
            "justificatif d'absence",
            "tarif",
        ),
    ),
)

# What kind of document it is — orthogonal to the subject, shown alongside it. Not used
# for filing yet; it is cheap to compute and useful when reading what the rules did.
#
# ORDER MATTERS: the first type with enough evidence wins, so list the most specific
# first. A corrigé quotes the test it answers, and a test is full of exercises.
DEFAULT_DOC_TYPES: tuple[Category, ...] = (
    Category("Corrigé", strong=("corrigé", "correction")),
    Category(
        "Contrôle",
        strong=("contrôle", "évaluation", "interrogation", "devoir surveillé"),
    ),
    Category("Devoir maison", strong=("devoir maison",)),
    Category("Leçon", strong=("leçon", "cours"), keywords=("à retenir", "définition", "propriété")),
    Category("Exercices", strong=("exercice",), keywords=("fiche d'exercices", "activité")),
)
