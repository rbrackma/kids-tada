import type { Same } from '../index'
import type fr from './fr'

const en: Same<typeof fr> = {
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
        a: 'Yes, when on the Wi-Fi and knowing the address: Admin has no password yet. Nobody can read your passwords there, but anyone can change settings or give coins.',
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
        a: 'Their ticked tasks, coins, rewards and screen time. With the school: homework, timetable and grades. With the scanner and OneDrive: the names of files. The “Database” page shows everything, table by table.',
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
  daily: {
    title: '🏠 Every day',
    items: {
      mistake: {
        q: 'A child ticked a task by mistake.',
        a: 'Admin → Family → Tasks: undo the tick. The coin is taken back, and the task returns to the kiosk.',
      },
      google: {
        q: 'Do I need a Google account?',
        a: 'No. Lists can be made in Admin → Family → Lists. Google Tasks is an option, to manage tasks from anywhere.',
      },
      offline: {
        q: 'Does it work without the internet?',
        a: 'The kiosk, lists made in Admin and coins, yes, as long as the home Wi-Fi works. School, new GIFs and screen time wait until the internet is back.',
      },
      orange: {
        q: 'Why is ⚙️ orange on the kiosk?',
        a: 'A connection stopped working: Google, Steam, Family Link… Tap ⚙️: each card says what to do, step by step.',
      },
      power: {
        q: 'What about after a power cut?',
        a: 'Nothing to do. Kids-TaDa starts again with the NAS, and the kiosk reconnects by itself.',
      },
      cost: {
        q: 'What does it cost?',
        a: 'Nothing. Kids-TaDa is open source: you can use it, copy it and improve it.',
      },
    },
  },
}

export default en
