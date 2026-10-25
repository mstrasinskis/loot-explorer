---
title: Settings, your passkeys, the backup token and the theme
tags: [help, settings, passkey, backup token, token, new token, remove the token, sign in, create a catalog, account, sign out, sign out everywhere, delete catalog, costs, theme]
---

*Settings* in the menu holds your account, your passkeys, the notes about you, the statistics of the AI requests and the refresh of the functions. The theme is in the menu itself.

## Your keys

A catalog has no email or password. Its keys are your passkeys, which open it with your device's unlock, and a token, a long string that you keep somewhere safe. A catalog created with a passkey has no token until you make a backup token in Settings; one created with a token has that token, and your passkeys can open it too. Your things, photos, notes and chats are stored locked, so no one can read them without one of your keys, not even the server's owner. A catalog whose last key is gone is lost for good: lost passkeys without a token, or a lost token without a passkey. Keep a second key.

*Account* in Settings shows which key opened the catalog here. When you opened it with the token, it shows the token hidden, with a button that shows it and one that copies it. After a sign-in with a passkey, it shows no token: it says that the token stays the key of last resort when the catalog has one, or that a backup token is a second key when it has none.

## The backup token

*Make a backup token*, under *Account* on a catalog without a token, makes one after a confirmation. The token is shown once: save it in a password manager or another safe place, tick *I saved my token* and press *Done*. Make one before your passkeys could be lost, and for a browser that cannot use passkeys, where *I have a token* on the start screen opens the catalog.

On a catalog with a token, *New token* replaces it after a confirmation. The old one stops working at once, on every device, and your passkeys and the devices signed in with them stay. The new token is shown once, as the backup token is. Make one when the token may have leaked, or when you lost it but can still sign in with a passkey. *Remove the token*, shown after a sign-in with a passkey, removes the token after a confirmation, so that only your passkeys open the catalog; a catalog without a passkey keeps its token.

## Starting a catalog

The start screen offers *Create a new catalog*, *I have a token* and, in a browser that can use passkeys, *Sign in with a passkey*. *Create a new catalog* opens the step *Your new catalog*: check the name under *Name of this device*, *This device* unless you change it, and press *Create with a passkey*. The device asks for its unlock, sometimes twice, and the catalog opens with no token. A device whose passkeys cannot open a catalog says so, and *Create with a token instead* creates it with a token, which the screen shows once; tick *I saved my token* to go on. In a browser that cannot use passkeys, *Create a new catalog* creates it with a token at once. Some servers create catalogs only with a sign-up password, which the step then asks for: ask the server's owner for it.

## Account

*Account* also shows the day the catalog was created and how many things it holds. *Sign out* closes the catalog on this device, after a confirmation, and keeps it on the server: a passkey opens it again, or the token if the catalog has one. The photos of your things stay on a device once they have shown there, so that they load at once, and signing out or deleting the catalog removes them from it. *Delete catalog* deletes the catalog with all its things, photos and statistics, after a confirmation that names how many things go. This cannot be undone, and no passkey or token opens it from then on.

## Passkeys

A passkey signs you in with your device's unlock, such as a fingerprint, a face or the device's PIN, without a token. Your password manager, such as iCloud Keychain or Google Password Manager, keeps it and syncs it to your other devices.

To add one, open *Passkeys* in Settings, type a *Name*, such as the device's, and press *Add a passkey*. The device asks for its unlock, sometimes twice. Some devices and browsers cannot open a catalog with a passkey: they say "This device's passkeys can't open a catalog, so none was added.", and the token stays the way in there. A browser that cannot make passkeys at all says "This browser can't make passkeys."

The list shows each passkey's name, when it was added and when it was last used, or *Not used yet*.

## Signing in with a passkey

*Sign in with a passkey* on the start screen asks the device for its unlock and opens the catalog. The device stays signed in for 30 days; then the start screen says *Your sign-in expired*, and the passkey or the token opens the catalog again.

When you are signed in with a passkey, the changes of the catalog's keys ask for your passkey first: making or removing the token, adding or removing a passkey and deleting the catalog each ask the device for its unlock before they happen, and their confirmation says *Your passkey confirms it.* Opened with the token, the catalog asks for no passkey.

- **Remove**, beside a passkey in *Passkeys*, takes it off the list after a confirmation: it no longer opens the catalog, and the devices already signed in with it stay signed in until they sign out. Your password manager still holds it, and you can delete it there. The only passkey of a catalog without a token cannot be removed: the list says *The only key to this catalog. Make a backup token before removing it.*
- **Sign out everywhere** signs out, after a confirmation, every device that a passkey signed in, this one too if a passkey signed it in. The token, if the catalog has one, keeps working.

If you think someone else can open your catalog, remove the passkeys you do not know, press *Sign out everywhere* and, when the catalog has a token, make a *New token*.

## AI use

The statistics of every AI request of this catalog: the days, the number of requests, what they cost in all, the tokens, and the averages per request. Under them, *Dictation* gives the part that the transcriptions of the microphone took, its requests, cost and tokens, or says *No dictation yet.*, and *Privacy checks* the part that the checks of photos for personal data took, or says *No privacy checks of photos yet.* *Show what each AI request cost* shows or hides the cost under the chat's answers, the sessions' turns, the photo recognitions, the privacy checks of photos and the refresh of the functions. It is on by default, and it is a setting of this browser.

The server lets each catalog make a limited number of AI requests a minute, 20 unless its owner set another: a photo's recognition, a message, a dictation and a check of a photo each count. Past it, the request fails with "Too many AI requests in a minute. Wait a moment and try again.", costs nothing, and works again a moment later. Saving things does not count.

## Functions

*Refresh functions* asks the AI for the functions of each thing whose text it has not read yet, with the progress and the result under the button.

## Theme

The *Theme* row in the menu switches between *Auto*, which follows the device, *Light* and *Dark*. The choice is kept in this browser.
