"""The read-me inside the offline pack (ADR-0045), in the household's language (ADR-0051)."""

DAY_FORMATS = {"fr": "%d/%m/%Y", "en": "%d/%m/%Y", "de": "%d.%m.%Y", "nl": "%d/%m/%Y"}

# language -> (file name, text)
OFFLINE_README = {
    "fr": ("LISEZ-MOI.txt", """\
Kids Tada — pack hors ligne
===========================

Généré le {date} à {time} pour la période du {start} au {end}.

Comment l'utiliser :
1. Décompresse ce fichier zip n'importe où (une clé USB, le bureau, peu importe).
2. Ouvre kids-tada-offline.html avec un navigateur (double-clic dessus suffit).
   Aucune connexion, aucune installation : la page fonctionne seule.
3. Chaque enfant peut cocher ses tâches du jour ; la page garde tout en mémoire
   même si tu la fermes et la rouvres.
4. De retour à la maison, note le nombre de pièces affiché pour chaque enfant
   et ajoute-le dans Admin → Famille → Pièces.

Cette page ne contient aucun mot de passe ni identifiant, et ne se connecte à
rien : elle ne peut ni voir ni modifier quoi que ce soit sur le NAS.
"""),
    "en": ("README.txt", """\
Kids Tada — offline pack
========================

Made on {date} at {time} for {start} to {end}.

How to use it:
1. Unzip this file anywhere (a USB stick, the desktop, it doesn't matter).
2. Open kids-tada-offline.html in a browser (a double-click is enough).
   No connection, nothing to install: the page works on its own.
3. Each child can tick the day's tasks; the page remembers everything,
   even if you close it and open it again.
4. Back home, note the number of coins shown for each child
   and add it in Admin → Family → Coins.

This page contains no password and no username, and connects to nothing:
it can neither see nor change anything on the NAS.
"""),
    "de": ("LIESMICH.txt", """\
Kids Tada — Offline-Paket
=========================

Erstellt am {date} um {time} für den Zeitraum vom {start} bis {end}.

So geht's:
1. Entpacke diese Zip-Datei irgendwo (USB-Stick, Desktop, ganz egal).
2. Öffne kids-tada-offline.html mit einem Browser (ein Doppelklick genügt).
   Keine Verbindung, keine Installation: Die Seite funktioniert allein.
3. Jedes Kind kann seine Aufgaben des Tages abhaken; die Seite merkt sich
   alles, auch wenn du sie schließt und wieder öffnest.
4. Wieder zu Hause: Notiere die Münzen, die für jedes Kind angezeigt werden,
   und trage sie in Admin → Familie → Münzen ein.

Diese Seite enthält weder Passwort noch Benutzernamen und verbindet sich mit
nichts: Sie kann auf dem NAS nichts sehen und nichts ändern.
"""),
    "nl": ("LEES-MIJ.txt", """\
Kids Tada — offlinepakket
=========================

Gemaakt op {date} om {time} voor de periode van {start} tot {end}.

Zo gebruik je het:
1. Pak dit zipbestand uit waar je wilt (een usb-stick, het bureaublad, maakt niet uit).
2. Open kids-tada-offline.html in een browser (dubbelklikken volstaat).
   Geen verbinding, niets te installeren: de pagina werkt op zichzelf.
3. Elk kind kan de taken van de dag afvinken; de pagina onthoudt alles,
   ook als je ze sluit en weer opent.
4. Weer thuis: noteer hoeveel munten er bij elk kind staan
   en voeg ze toe in Admin → Gezin → Munten.

Deze pagina bevat geen wachtwoord en geen gebruikersnaam, en maakt nergens
verbinding mee: ze kan op de NAS niets zien en niets veranderen.
"""),
}
