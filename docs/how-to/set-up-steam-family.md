# Set up a Steam Family (one parent account, supervised child accounts)

This guide is for a household that hasn't set up Steam's parental controls yet, or isn't sure it
did it right. It covers the **Steam side only**: one parent ("adult") account, one account per child,
all in one **Steam Family**, each child with a daily playtime limit. Kids-TaDa's
[Steam module](enable-steam.md) then grants extra minutes on top of that limit as a reward.

> Steam's menus change over time. The names below are what Steam shows as of December 2026, in
> English. If a label differs, look for the same idea nearby. Steam's own help page,
> <https://help.steampowered.com/> → "Steam Families", is the reference.

---

## What you end up with

| Account | Role in the Steam Family | Who signs in with it |
|---|---|---|
| The parent's own Steam account | **Adult** — manages the children, approves their requests | The parent. Kids-TaDa's module signs in to it too, through a QR code you approve in the Steam mobile app (see [Enable the Steam module](enable-steam.md)). |
| One account per child | **Child** — limited by the parent's settings | The child, on their PC / Steam Deck |

A Steam Family holds **up to 6 members**, adults and children together.

> ⚠️ **Leaving a Steam Family is not free.** Someone who leaves (or is removed) can't join another
> family for a while, and the freed slot can't be refilled right away either. Steam's cooldown is
> about a year. Plan who belongs in the family before you invite anyone.

**Old "Family View" (PIN)?** Before 2024, Steam's parental control was *Family View*: a PIN that
locks parts of Steam on one account. It has **no time limits**, so Kids-TaDa can't do anything
with it. If a child's account still asks for a Family View PIN, add that account to a Steam
Family as below. Steam offers to move its settings over, or you turn Family View off in that
account's **Settings → Family**.

---

## 1. Secure the parent account first

The parent account will control the children, and Kids-TaDa will hold a sign-in token for it.

1. Sign in at <https://store.steampowered.com/> with the parent account.
2. Turn on **Steam Guard with the Steam mobile app** (Account details → *Manage Steam Guard*). The
   mobile app is also where you'll get your children's "more time" requests, and **it's how
   Kids-TaDa signs in**: you scan a QR code with it, never type a password anywhere.
3. Use a strong password that you don't use anywhere else.

See [How the Steam connection works](steam-connection-explained.md#1-steam-guard-in-the-steam-app-once-if-it-isnt-set-up-yet)
for screenshots of the Steam Guard setup (phone number, email confirmation, SMS code).

## 2. Create a Steam account for each child

Skip this for a child who already has an account.

1. Sign out, and go to <https://store.steampowered.com/join/>.
2. Use an email address **you** control. A parent mailbox alias such as `you+childname@…` works
   with most providers, and keeps the recovery email in your hands.
3. Pick an account name and a password. Write both down somewhere safe; the child will sign in
   with them.
4. Check the minimum age in Steam's Subscriber Agreement for your country. The child's account is
   created and owned under your responsibility.

## 3. Create the Steam Family

From the **parent** account:

1. Open <https://store.steampowered.com/account/familymanagement>. In the Steam client:
   **Steam → Settings → Family**.
2. Choose **Create a Family**, and give it a name.

## 4. Invite each child as a *Child*

Still from the parent account, on the Family page:

1. **Invite a member** → search for the child's account (by account name or profile link).
2. Choose the role **Child**. ⚠️ Don't pick *Adult* by mistake: an adult can't be limited, and
   changing the role later may mean leaving and re-joining (see the cooldown above).
3. Sign in **as the child** (or let them do it), open the invitation from the email or from the
   child's own Family page, and **accept** it.

The child now appears under **Children** on the parent's Family page.

## 5. Set each child's limits

On the parent's Family page, select the child:

- **Playtime** — turn on the daily limit and set **minutes per day for every day of the week**. This
  is the limit Kids-TaDa raises. A day with *no* limit can't be raised: a reward on that day is
  recorded, but changes nothing. You can also set the **hours** the child may play (e.g. not
  after 21:00). Kids-TaDa never changes those; a reward only adds minutes.
- **Library / Store / Community / Chat** — what the child may access. These have nothing to do with
  Kids-TaDa; choose what suits your family.

Ask the child to sign in to Steam on their PC. Their client shows the time left today.

## 6. Note the SteamIDs (for Kids-TaDa)

Kids-TaDa knows each child by their **SteamID64**: 17 digits starting with `7656`. That is not
their account name. You'll get them in [Enable the Steam module](enable-steam.md), step 3, from
the module itself. To look one up by hand, sign in as the child and open
<https://store.steampowered.com/account/>; it shows "Steam ID: 7656…".

---

## How a reward then works

The child finishes their task list on the kiosk and taps the 📱 card. Kids-TaDa then gives the
**whole account** N more minutes **for today**. Steam's playtime limit applies to everything the
child plays, so the game named in the rule ("Jeu") is only a label. At midnight, Steam goes
back to the normal daily limit by itself.

If the module isn't set up, or Steam refuses for any reason, the reward lands in Admin's
**À accorder** list. You then give the time yourself: in the Steam mobile app or on the Family
page, find the child's playtime and add the minutes for today. If the child has also sent a
**request for more time**, approving it does the same.

## Troubleshooting

| Symptom | What to check |
|---|---|
| The child isn't listed under *Children* | The invitation wasn't accepted yet, or they were invited as *Adult*. |
| The child plays past the limit | Is their PC signed in to the right account? Limits apply when Steam is online. Check the day's limit on the Family page. |
| Steam still asks the child for a PIN | Old Family View is still on, on that account (see "Old Family View" above). |
| Kids-TaDa grants, but the child sees no extra time | Ask them to restart Steam (ADR-0048, spike question 5), and check the limit on the Family page. |
