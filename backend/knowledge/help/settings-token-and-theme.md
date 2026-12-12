---
title: Settings, your account, your passkeys, the version and the theme
tags: [help, settings, answers, quick, thorough, restore, replace catalog, account, name, password, change password, forgot password, passkey, sign in, use a code, recovery code, new device, create a catalog, sign out, sign out everywhere, delete catalog, costs, export, import, backup, zip, move catalog, version, source code, report a problem, theme]
---

*Settings* in the menu holds your account, your passkeys, the notes about you, how the chat answers, the statistics of the AI requests, the refresh of the functions, the export and import of your catalog, and the version of the app. The theme is in the menu itself.

## Your name and password

A catalog has a name and a password, which you choose when you create it. The name has 3 to 40 characters and no other catalog on the server can have it, whatever its capitals; the password has 12 to 128 characters, and a password manager can make and keep it for you. There is no email: nothing is sent to you. Together they sign you in on every device, and a passkey can sign you in instead of them.

If you forget the password, a passkey of your catalog sets a new one: see *Forgot your password?* below. Without a passkey, ask whoever runs the server: they can give you a recovery code, which *Use a code* takes, or set a new password. The server stores your things, photos, notes and chats as they are, so whoever runs it can read them.

## Signing in and starting a catalog

The start screen opens on *Sign in*: type the catalog's *Name* and *Password* and press *Sign in*. A wrong name or password says "The name or the password isn't right." After several wrong passwords in a row, the server waits a while before it takes the next one, and the screen says "Too many wrong passwords in a row. Wait a few minutes and try again."; a passkey still signs in meanwhile. In a browser that can use passkeys, *Sign in with a passkey* asks the device for its unlock instead.

*Create a new catalog*, under *No catalog on this server yet?*, asks for a *Name*, a *Password* and the same password again under *Password again*, then *Create catalog* opens your new catalog. A name that another catalog has says "Another catalog has this name. Choose another one." Some servers create catalogs only with a sign-up password, and the form then asks for it under *Sign-up password*: ask the server's owner for it. A server that already holds its catalog creates no more, and says to sign in instead. *Back to sign in* returns to *Sign in*.

Right after *Create catalog*, a browser that can make passkeys asks *Add a passkey?*. Keep or change the *Name of the passkey*, which comes from the kind of device, and press *Add a passkey*: the device asks for its unlock, and the catalog opens. *Not now* opens the catalog without one, and Settings can add one later.

*Forgot your password?*, under *Sign in*, sets a new password with a passkey of your catalog: type the *New password* and the same under *New password again*, press *Confirm with a passkey*, and unlock the device. No name is needed: the passkey names the catalog. Every other device signs out, your passkeys stay, and the catalog opens on this device. A passkey that the catalog does not know says "The server doesn't know this passkey. Without a passkey of your catalog, whoever runs this server can set a new password." A browser that cannot use passkeys says so, and then only whoever runs the server can set a new password.

*Use a code*, under *Sign in*, signs in with a recovery code that whoever runs the server gave you, when no device of yours has a passkey of the catalog. Type the catalog's *Name* and the *Code*, sixteen letters and digits in four groups, in capitals or not, press *Sign in with the code*, and unlock the device: it makes a passkey of its own, named after the kind of device, and the catalog opens. Every other device signs out, and each signs in again with your password or its passkey. A code serves once and lasts an hour, and a new code replaces the last. A wrong name or code, or one that has expired, says "The name or the code isn't right, or the code has expired. Whoever runs this server can give you a new one." A device that already holds a passkey of the catalog says so: sign in with it instead. A browser that cannot make passkeys cannot use a code either, and says so.

A device stays signed in for 30 days; then the start screen says *Your sign-in expired*, and your password or a passkey signs you in again.

## Account

*Account* in Settings says *Signed in as* with the catalog's name, the day it was created and how many things it holds.

- **Change password** asks for the *Current password*, then the *New password* twice, and *Save password* saves it. This device stays signed in, and every other device signs in again with the new password.
- **Sign out** closes the catalog on this device at once and keeps it on the server: your name and password, or a passkey, open it again. The photos of your things stay on a device once they have shown there, so that they load at once, and signing out or deleting the catalog asks the browser to remove them.
- **Sign out everywhere** signs out every device, this one too, after a confirmation. Your password and your passkeys sign in again.
- **Delete catalog** deletes the catalog with all its things, photos and statistics. It asks for your password, and names how many things go. This cannot be undone, and nothing opens the catalog from then on.

Deleting the catalog, adding a passkey and removing one each ask for your password under *Your password* before they happen. A wrong one says "This isn't the catalog's password.", and you can try again.

If you think someone else can open your catalog, change the password, remove the passkeys you do not know and press *Sign out everywhere*.

## Passkeys

A passkey signs you in with your device's unlock, such as a fingerprint, a face or the device's PIN, instead of your name and password. Your password manager, such as iCloud Keychain or Google Password Manager, keeps it and syncs it to your other devices. A passkey is optional: the password always signs in. A passkey also sets a new password if you forget yours, so keep one in a password manager that only you can open.

To add one, open *Passkeys* in Settings, type a *Name*, such as the device's, and press *Add a passkey*. Enter your password, then the device asks for its unlock. A device that already holds a passkey for this catalog says so. A browser that cannot make passkeys says "This browser can't make passkeys.", and on the start screen it shows no *Sign in with a passkey*.

The list shows each passkey's name, when it was added and when it was last used, or *Not used yet*. **Remove**, beside a passkey, takes it off the list after your password: it no longer signs in, and the devices already signed in with it stay signed in until they sign out. Your password manager still holds it, and you can delete it there. A passkey that the catalog no longer knows says, on the start screen, "The server doesn't know this passkey. Sign in with your password, and check the passkeys in Settings."

## AI use

*Answers*, at the top of *AI use*, chooses how the chat and Before you buy answer: *Thorough*, the default, gives fuller answers, which take longer and cost more, and *Quick* answers sooner and costs less. The line under it says what the chosen one gives. The choice is your catalog's: it applies on every device from your next message, in a chat or a session already under way too. Some servers offer no choice, and Settings then shows no *Answers*. The search for things that could replace each other and the refresh of the functions work the same way in both.

The statistics of every AI request of this catalog: the days, the number of requests, what they cost in all, the tokens, and the averages per request. Under them, *Dictation* gives the part that the transcriptions of the microphone took, its requests, cost and tokens, or says *No dictation yet.* *Show what each AI request cost* shows or hides the cost under the chat's answers, the sessions' turns, the photo recognitions, the things added from a photo, the refresh of the functions and the import of a catalog. It is on by default, and it is a setting of this browser.

The server lets each catalog make a limited number of AI requests a minute, 20 unless its owner set another: a photo's recognition, a message, a dictation and an import each count. Past it, the request fails with "Too many AI requests in a minute. Wait a moment and try again.", costs nothing, and works again a moment later. Saving things does not count.

## Functions

*Refresh functions* asks the AI for the functions of each thing whose text it has not read yet, with the progress and the result under the button.

## Export and import

*Export catalog*, under *Export and import* in Settings, saves your catalog on this device as a ZIP file: every thing with its fields, notes, functions and photo, and the notes about you. The marks *Loved* and *Rethink* go with the things. Your Before you buy sessions, the chat and the statistics of AI use stay out. The file is not encrypted: anyone who has it can read your catalog, so keep it as safe as you would the catalog itself, and delete the copies you no longer need.

*Import* asks for such a file and, after a confirmation that names it, adds its things to this catalog. Each comes in as a new thing, even one the catalog has already, so importing the same file twice adds every thing twice. The notes about you that the catalog lacks are added after yours. The app then makes the new things searchable, which spends AI credits, and the line under the button says how many things and notes it added, with the cost when the costs are shown. If that last step fails, the things stay, and the searches find each once you save it again in its editor. The photos come in as they are.

*Replace catalog*, beside *Import*, restores a catalog from such a file without duplicates: after a confirmation that names the file and how many things you have, your things and the notes about you are deleted, with their photos, and the file's take their place. It cannot be undone, so export the catalog first if you may want it back. Your chat, your Before you buy sessions and the statistics of AI use stay, but a thing that the chat named before opens as *Item not found*. Like *Import*, it makes the things searchable, which spends AI credits, and the line under the buttons says what replaced your catalog. A file that is refused changes nothing.

To move your catalog to another server, export it here and import it there, into a new catalog.

A file that is not an export of the app, a damaged one, one from a version of the app that this one cannot read, one larger than the server takes, or one whose notes about you would make more than 100 with yours adds nothing, and an alert says why.

## Version

*Version*, at the end of Settings, names the version of Loot Explorer that the server runs, such as *Loot Explorer 0.2.0*. Name it when you report a problem. The app is free software under the GNU Affero General Public License, and *Source code* opens the source of this version in a new tab. If the version cannot be read, the section says "Couldn't read the version." with *Try again*, and the rest of Settings works as before.

## Theme

The *Theme* row in the menu switches between *Auto*, which follows the device, *Light* and *Dark*. The choice is kept in this browser.
