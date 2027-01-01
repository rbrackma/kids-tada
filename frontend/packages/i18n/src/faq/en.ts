import type { Same } from '../index'
import type fr from './fr'

const en: Same<typeof fr> = {
  start: {
    title: '👋 Before you start',
    items: {
      what: {
        q: 'What is Kids-TaDa, and who is it for?',
        a: 'A screen on the wall shows the children what there is to do. They tick it off themselves and earn coins. The parents prepare everything on their phone, in Admin.\n\nIt was made by a family that was tired of repeating itself. It can help when every request turns into a discussion, because the screen asks, not you. It is not a treatment and replaces no advice from a doctor or therapist.',
      },
      try: {
        q: 'Can I try it without installing anything?',
        a: 'Yes. The demo on kidstada.fr shows the children’s screen and Admin, with a made-up family. Touch everything: nothing you change is kept.',
      },
      tablet: {
        q: 'Which tablet do I need?',
        a: 'A 10 to 14 inch tablet, hung vertically: Android with Chrome 84 or later, or an iPad with iOS 14.5 or later. A Chromebook or a PC works too: it only has to open a web page.\n\nA phone is too narrow for the children’s screen. For Admin it is just right.',
      },
      server: {
        q: 'Does it work without a NAS?',
        a: 'Yes, but something at home has to be on all the time: a NAS or a small computer, with Docker and an Intel or AMD processor. 4 GB of memory is recommended.\n\nA Raspberry Pi can be the screen, but not the server. Only a Synology NAS is used every day so far; other computers should work, but are less tried.',
      },
      hard: {
        q: 'Is it hard to install?',
        a: 'You need somebody who isn’t afraid of typing a few commands on the NAS or computer. After that, the screen guides you, and everything else is done with a finger in Admin.',
      },
      google: {
        q: 'Do I need a Google account?',
        a: 'No. Lists can be made in Admin → Family → Lists. Google Tasks is an option, to manage tasks from anywhere.',
      },
      choose: {
        q: 'Do I have to connect the school, Steam or Google?',
        a: 'No. Tasks, coins and rewards work on their own. You add the rest only if you want it: school (Pronote, Schulmanager), screen time (Steam, Google Family Link, Microsoft Family Safety), scanner, OneDrive.',
      },
      language: {
        q: 'Which languages does it speak?',
        a: 'French, English, German and Dutch. You choose one for the household in Admin → System → Language. What you type yourself, such as the tasks, stays as you wrote it. The guides on GitHub are in English.',
      },
      cost: {
        q: 'What does it cost?',
        a: 'Kids-TaDa itself: nothing, and there are no ads. It is open source: you can use it, copy it and improve it.\n\nYou do need the NAS or computer, and a tablet. The 14-inch Android tablet in our home cost about 250 €.',
      },
      ask: {
        q: 'I can’t find my answer. Where can I ask?',
        a: 'In the project’s discussions on GitHub, in English, French, German or Dutch. You need a free GitHub account to write. Everything there is public: leave out children’s names, photos and schools.',
      },
    },
  },
  passwords: {
    title: '🔒 My passwords',
    items: {
      where: {
        q: 'Where are my passwords kept?',
        a: 'On your NAS, at home, and nowhere else. The Giphy key and the school logins are encrypted, like the sign-ins to Google, Steam and Microsoft. You type them once in Admin; Kids-TaDa tries them, then keeps them.',
      },
      stolen: {
        q: 'What if somebody steals the database file?',
        a: 'Your passwords stay unreadable. The key that opens them is in another folder (“secrets”), and not in a copy of the database.\n\nThe rest can be read: tasks, coins, homework, grades. So keep your backups safe, and the key away from the database.',
      },
      nas: {
        q: 'What if somebody steals the whole NAS?',
        a: 'Then everything can be read: Kids-TaDa starts by itself after a power cut, so the key has to be on the NAS.\n\nAn encrypted volume protects you if only the disks are stolen. On Synology you choose this when you create the volume. Against theft of the whole NAS, the volume’s key also has to be kept on a second NAS.',
      },
      plain: {
        q: 'What isn’t encrypted?',
        a: 'The OneDrive sign-in: the program that keeps it can’t read an encrypted file. It opens the child’s OneDrive, nothing else.\n\nAnd everything that isn’t a password: tasks, coins, homework, grades. The sign-ins to Google, Family Link, Steam and Family Safety are encrypted.',
      },
      see: {
        q: 'Can I see a password I typed again?',
        a: 'Not in Admin: no page shows it, not even to you. If a connection fails, look at “It doesn’t work?” under its form.\n\nAs a last resort, the NAS administrator can read it back there, with a command given in the same place. For security, that is the only way.',
      },
      switchedOff: {
        q: 'I switched a module off. Is its password still there?',
        a: 'Yes, encrypted, until you decide. “Today” asks whether to keep or erase it, and the kiosk’s ⚙️ reminds you. Once erased, nobody can read it again.\n\nHomework or screen time it already read stays on the NAS. The command that erases it is on the module’s card, in System → Modules.',
      },
      leaked: {
        q: 'I think somebody knows one of my passwords. What now?',
        a: 'Change it with the service first (school, Giphy, Google…), then in Admin. The old one is then useless.',
      },
    },
  },
  network: {
    title: '📶 The home network',
    items: {
      http: {
        q: 'Is what I type protected on the Wi-Fi?',
        a: 'Not entirely. Between your phone and the NAS, Kids-TaDa speaks “http”, without encryption. Somebody already on your Wi-Fi, with the right tools, could see a password while you type it. Afterwards it never travels there again.\n\nTowards the school or Giphy, everything is encrypted. It is a risk to accept, or to remove with a tunnel (next question).',
      },
      tunnel: {
        q: 'How can I better protect what I type?',
        a: '• A good Wi-Fi password, and the guest network for visitors.\n• An encrypted tunnel such as Tailscale, on the NAS and on your phone. You then open Admin at the NAS’s Tailscale address, and everything that travels is encrypted.\n• Never open Kids-TaDa’s ports to the internet.',
      },
      child: {
        q: 'Can my child open Admin?',
        a: 'Yes, when on the Wi-Fi and knowing the address, unless you set a code: Admin → System → Security → “Admin code”. Each device asks for it once; the children’s screen never does.\n\nWithout a code, anyone can change settings or give coins there, but not read your passwords.',
      },
      forgotten: {
        q: 'I forgot the Admin code.',
        a: 'Switch it off on the NAS, over SSH, with an administrator account:\n\nsudo docker exec kids-tada-backend python -m app.admin_code_off\n\nAdmin then opens without a code, and you can choose a new one. Nothing else changes.',
      },
      internet: {
        q: 'Can it be reached from the internet?',
        a: 'No, as long as you don’t open a port on your router. Kids-TaDa is made for the home. To use it from outside, take a tunnel such as Tailscale.',
      },
    },
  },
  data: {
    title: '👨‍👩‍👧 The family’s data',
    items: {
      kept: {
        q: 'What does Kids-TaDa keep about my children?',
        a: 'Their ticked tasks, coins, rewards and screen time, with the apps and games used (Screens → Screen stats, where you can delete it all). With the school: homework, timetable and grades. With the scanner and OneDrive: the names of files. The “Database” page shows everything, table by table.',
      },
      sent: {
        q: 'Is anything sent anywhere?',
        a: 'Only to the services you connect, and only what they need: a ticked homework to Pronote, words to search to Giphy. No advertising, no statistics sent.',
      },
      backup: {
        q: 'How do I make a backup?',
        a: 'Copy the NAS’s Docker volumes “kids-tada-…-data”, and the “secrets” folder to another place. Without the key, everything comes back except the passwords, which you type again in Admin.',
      },
    },
  },
  updates: {
    title: '🔄 Updates',
    items: {
      how: {
        q: 'How do updates arrive?',
        a: 'By themselves, if you use the ready-made images:\n\n1. An improvement is finished on GitHub, where the project lives.\n2. GitHub builds the new images and publishes a numbered release (v1.138.0, for example).\n3. On your NAS, a small program, Watchtower, looks for something new every 5 minutes. It downloads the images that changed and restarts their containers.\n\nIt takes a few minutes in all. During the restart, the screen may say that the server doesn’t answer; then it reloads by itself. Tasks, coins and settings stay: they are kept separately.',
      },
      new: {
        q: 'What is new in a release?',
        a: 'Each release has its page on GitHub, with the list of changes. Compare its number with yours: in Admin, it is below the menu, next to “kids-tada-backend” and “kids-tada-admin-ui” (on a phone, tap ☰).',
      },
      database: {
        q: 'Why do I have to update the database?',
        a: 'A new release sometimes needs one more field in the database, to keep something new. This message then appears on the screen and at the top of Admin:',
        after: 'Tap the green button: it takes a few seconds. Nothing is deleted or changed, only empty fields are added. Until then, whatever needs them may show an error; the rest works.\n\nIf the message says something has to be done by hand, follow the guide it points to.',
        picture: 'Example of the message: the database needs an update, with a green button',
      },
      nothing: {
        q: 'Nothing new arrives. Why?',
        a: '• There is no new release: look at the releases page.\n• GitHub couldn’t build the images: the builds page then shows a red cross.\n• Admin shows “build from …” instead of a number: Kids-TaDa was built on the NAS. Watchtower leaves it alone; to update, run “git pull” and then “scripts/build-from-source.sh” on the NAS.\n• Watchtower is stopped, or no longer has access to the images: the guide says how to check.\n\nA new module or setting can also need a “git pull” on the NAS: Watchtower only changes the images.',
      },
    },
  },
  daily: {
    title: '🏠 Every day',
    items: {
      mistake: {
        q: 'A child ticked a task by mistake.',
        a: 'Admin → Family → Tasks: undo the tick. The coin is taken back, and the task returns to the kiosk.',
      },
      pretend: {
        q: 'My child ticks tasks without doing them.',
        a: 'Undo the tick in Admin → Family → Tasks: the coin is taken back.\n\nIf it happens often, switch on “Strict mode” in Admin → System → Children, under their name: after tapping a task, they have to wait, then confirm.',
      },
      coins: {
        q: 'What are the coins for?',
        a: 'For what you decide: an ice cream, a film, a later bedtime. Make the rewards and their price in Admin → Family → Rewards, and tap “Use” there when one is taken.',
      },
      time: {
        q: 'Can a finished list give screen time?',
        a: 'Yes: choose the list and the minutes in Admin → Family → Screens. With Steam, Google Family Link or Microsoft Family Safety connected, the time can be added by itself. Without them, you give it by hand.',
      },
      offline: {
        q: 'Does it work without the internet?',
        a: 'The kiosk, lists made in Admin and coins, yes, as long as the home Wi-Fi works. School, new GIFs and screen time wait until the internet is back.',
      },
      own: {
        q: 'Can my child have a screen of their own?',
        a: 'Yes: each child has an address that shows only them, on their tablet for example. It is in Admin → System → Children, under their name, with a QR code.\n\nIt is not a lock: whoever types another child’s address sees that screen.',
      },
      orange: {
        q: 'Why is ⚙️ orange on the kiosk?',
        a: 'A connection stopped working: Google, Steam, Family Link… Tap ⚙️: each card says what to do, step by step.',
      },
      power: {
        q: 'What about after a power cut?',
        a: 'Nothing to do. Kids-TaDa starts again with the NAS, and the kiosk reconnects by itself.',
      },
    },
  },
}

export default en
