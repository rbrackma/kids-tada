# Encrypt what crosses your Wi-Fi

Between your phone and the NAS, Kids-TaDa uses plain `http`. Somebody already on your Wi-Fi, with the skill to record
its traffic, could see a password **while you type it in Admin**. A tunnel closes that gap: everything between your phone
and the NAS is encrypted, and Kids-TaDa doesn't change.

**Do you need it?** With a good Wi-Fi password and visitors on the guest network, the risk is small. You type a password
once, and it never crosses the Wi-Fi again.

> Not tried on a real NAS with Kids-TaDa yet. The steps for the NAS come from
> [Tailscale's guide for Synology](https://tailscale.com/docs/integrations/synology). Tailscale is a company's service
> with a free plan for home use; the devices find each other through it.

| Step | What to do | Check |
|---|---|---|
| 1 | On the NAS, install Tailscale as its guide says: download the package from Tailscale, not from Synology's Package Center, whose version is out of date. Sign in | The NAS is listed on Tailscale's admin page, with an address that starts with `100.` |
| 2 | On your phone or PC, install Tailscale and sign in with the **same account** | Both devices are listed |
| 3 | Open `http://100.x.y.z:9999`, with the NAS's `100.` address | Admin opens and shows your children |
| 4 | Use this address for Admin from now on, above all when you type a password | |

The browser still says « Not secure »: it only sees `http`, not the tunnel around it.

**The kiosk tablet** can stay on the normal address. No password is typed on it. What it shows (tasks, homework, grades)
still crosses the Wi-Fi unencrypted.

**Never open Kids-TaDa's ports on your router** instead. Admin's optional code is made for a home, not for
the internet, and the modules don't ask for it.
