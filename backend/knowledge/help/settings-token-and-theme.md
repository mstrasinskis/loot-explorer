---
title: Settings, your account, your passkeys, the version and the theme
tags: [help, settings, answers, quick, thorough, credit, spending limit, restore, replace catalog, account, name, passkey, sign in, use a code, recovery code, new device, add a device, one-time code, syncs, create a catalog, sign out, sign out everywhere, delete catalog, costs, export, import, backup, zip, move catalog, version, source code, report a problem, theme]
---

*Settings* in the menu holds your account, your passkeys, the notes about you, how the chat answers, the statistics of the AI requests, the refresh of the functions, the export and import of your catalog, and the version of the app. The theme is in the menu itself.

## Your name and passkeys

A catalog has a name, which you choose when you create it, and passkeys, which sign you in. There is no password and no email: nothing is sent to you. The name has 3 to 40 characters and no other catalog on the server can have it, whatever its capitals.

A passkey signs you in with your device's unlock, such as a fingerprint, a face or the device's PIN. Your password manager, such as iCloud Keychain or Google Password Manager, keeps it and can sync it to your other devices. Keep your passkeys in a password manager that only you can open: whoever opens it can open your catalog.

The app opens only at the server's HTTPS address, or at localhost on the computer that runs it, because browsers give passkeys nowhere else. At another address the start screen says *Open the secure address* and offers no way in.

The server stores your things, photos, notes and chats as they are, so whoever runs it can read them.

## Signing in and starting a catalog

The start screen opens on *Sign in*. *Sign in with a passkey* asks the device for a passkey of the server and its unlock, and the catalog opens. A passkey that the server does not know says "This server doesn't know this passkey. Use a code from Settings on a device that's signed in, or from whoever runs this server." A browser that cannot use passkeys says so, and offers no way in: try another browser, or another device.

*Create a new catalog*, under *No catalog on this server yet?*, asks for a *Name*, then *Create catalog* asks the device to make the catalog's first passkey, named after the kind of device, and the catalog opens. A name that another catalog has says "Another catalog has this name. Choose another one." Some servers create catalogs only with a sign-up password, and the form then asks for it under *Sign-up password*: ask the server's owner for it. A server that already holds its catalog creates no more, and says to sign in instead. *Back to sign in* returns to *Sign in*.

*Use a code*, under *Sign in*, brings in a device that holds no passkey of your catalog. Type the catalog's *Name* and the *Code*, sixteen letters and digits in four groups, in capitals or not, press *Sign in with the code*, and unlock the device: it makes a passkey of its own, named after the kind of device, and the catalog opens.

- A code from *Add a device*, in Settings on a device that is signed in, lasts ten minutes and signs no other device out.
- A recovery code from whoever runs the server, for when no device of yours has a passkey that the server knows, lasts an hour. It signs every other device out, and each signs in again with its passkey.

A code serves once, and a new code replaces the last. A wrong name or code, or one that has expired, says "The name or the code isn't right, or the code has expired." with where to get a new one. A device that already holds a passkey of the catalog says so: sign in with it instead. A browser that cannot make passkeys cannot use a code either, and says so.

A device stays signed in for 30 days; then the start screen says *Your sign-in expired*, and a passkey signs you in again.

## Account

*Account* in Settings says *Signed in as* with the catalog's name, the day it was created and how many things it holds.

- **Sign out** closes the catalog on this device at once and keeps it on the server: a passkey opens it again. The photos of your things stay on a device once they have shown there, so that they load at once, and signing out or deleting the catalog asks the browser to remove them.
- **Sign out everywhere** signs out every device, this one too, after a confirmation. Your passkeys sign in again.
- **Delete catalog** deletes the catalog with all its things, photos, statistics and passkeys. It names how many things go, and asks for a passkey of the catalog. This cannot be undone, and nothing opens the catalog from then on.

Deleting the catalog, adding a passkey, removing one and *Add a device* each ask you to confirm with a passkey of the catalog before they happen: press the dialog's button, and the device asks for a passkey and its unlock. A passkey of another catalog says "This passkey isn't one of this catalog's. Choose one of the catalog's passkeys.", and you can try again. *Cancel* changes nothing.

If you think someone else can open your catalog, remove the passkeys you do not know and press *Sign out everywhere*.

## Passkeys

*Passkeys* in Settings lists each passkey's name, when it was added and when it was last used, or *Not used yet*, and whether it *Syncs* through a password manager or *Stays on one device*, such as a security key's. If your only passkey stays on one device, the section asks you to add a second one, on another device or a security key, so that losing that device doesn't lock you out.

To add one, type a *Name*, such as the device's, and press *Add a passkey*. The dialog takes two presses: *Confirm* asks for a passkey of the catalog, then *Make the passkey* asks the device, or the phone or security key that will hold it, to make the new one. A device that already holds a passkey for this catalog says so. A browser that cannot make passkeys says "This browser can't make passkeys."

**Remove**, beside a passkey, takes it off the list once a passkey confirms it: it no longer signs in, and the devices already signed in with it stay signed in until they sign out. Your password manager still holds it, and you can delete it there. The last passkey has no *Remove*, because nothing else would sign in: add another one first.

**Add a device** gives a code for a phone or computer that has no passkey of the catalog. Confirm with a passkey, and the dialog *A code for the new device* shows the catalog's *Name* and the *Code*, and until when it works. On the new device, open Loot Explorer, choose *Use a code*, and type both. Type it on your own device alone: whoever has the name and the code can sign in. The code works once, for ten minutes, and *Done* closes the dialog; nothing keeps the code after it.

## AI use

*Answers*, at the top of *AI use*, chooses how the chat and Before you buy answer: *Thorough*, the default, gives fuller answers, which take longer and cost more, and *Quick* answers sooner and costs less. The line under it says what the chosen one gives. The choice is your catalog's: it applies on every device from your next message, in a chat or a session already under way too. Some servers offer no choice, and Settings then shows no *Answers*. The search for things that could replace each other and the refresh of the functions work the same way in both.

The statistics of every AI request of this catalog: the days, the number of requests, what they cost in all, the tokens, and the averages per request. Under them, *Dictation* gives the part that the transcriptions of the microphone took, its requests, cost and tokens, or says *No dictation yet.* *Show what each AI request cost* shows or hides the cost under the chat's answers, the sessions' turns, the photo recognitions, the things added from a photo, the refresh of the functions and the import of a catalog. It is on by default, and it is a setting of this browser.

The server lets each catalog make a limited number of AI requests a minute, 20 unless its owner set another: a photo's recognition, a message, a dictation and an import each count. Past it, the request fails with "Too many AI requests in a minute. Wait a moment and try again.", costs nothing, and works again a moment later. Saving things does not count.

The server's owner pays for its AI, and may set a limit on what it spends in a day, a week or a month. Once the credit or that limit is used up, every AI request fails with "The server's AI credit is used up. AI works again once its spending limit resets or its owner adds credit." until the limit resets or the owner adds credit. Your things, their photos and notes, the catalog and the export work as before.

## Functions

*Refresh functions* asks the AI for the functions of each thing whose text it has not read yet, with the progress and the result under the button.

## Export and import

*Export catalog*, under *Export and import* in Settings, saves your catalog on this device as a ZIP file: every thing with its fields, notes, functions and photo, a blurred photo with the photo as it was before, and the notes about you. The marks *Loved* and *Rethink* go with the things. Your Before you buy sessions, the chat and the statistics of AI use stay out. The file is not encrypted: anyone who has it can read your catalog, so keep it as safe as you would the catalog itself, and delete the copies you no longer need.

*Import* asks for such a file and, after a confirmation that names it, adds its things to this catalog. Each comes in as a new thing, even one the catalog has already, so importing the same file twice adds every thing twice. The notes about you that the catalog lacks are added after yours. The app then makes the new things searchable, which spends AI credits, and the line under the button says how many things and notes it added, with the cost when the costs are shown. If that last step fails, the things stay, and the searches find each once you save it again in its editor. The photos come in as they are.

*Replace catalog*, beside *Import*, restores a catalog from such a file without duplicates: after a confirmation that names the file and how many things you have, your things and the notes about you are deleted, with their photos, and the file's take their place. It cannot be undone, so export the catalog first if you may want it back. Your chat, your Before you buy sessions and the statistics of AI use stay, but a thing that the chat named before opens as *Item not found*. Like *Import*, it makes the things searchable, which spends AI credits, and the line under the buttons says what replaced your catalog. A file that is refused changes nothing.

To move your catalog to another server, export it here and import it there, into a new catalog.

A file that is not an export of the app, a damaged one, one from a version of the app that this one cannot read, one larger than the server takes, or one whose notes about you would make more than 100 with yours adds nothing, and an alert says why.

## Version

*Version*, at the end of Settings, names the version of Loot Explorer that the server runs, such as *Loot Explorer 0.2.0*. Name it when you report a problem. The app is free software under the GNU Affero General Public License, and *Source code* opens the source of this version in a new tab. If the version cannot be read, the section says "Couldn't read the version." with *Try again*, and the rest of Settings works as before.

## Theme

The *Theme* row in the menu switches between *Auto*, which follows the device, *Light* and *Dark*. The choice is kept in this browser.
