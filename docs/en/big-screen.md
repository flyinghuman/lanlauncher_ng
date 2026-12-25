# Big screen view

The big screen view is a web page served by the LLNG server, for a projector, TV or a screen at the entrance. The display only needs a browser (laptop, Raspberry Pi, Android TV stick): no LLNG and no pairing.

![Big screen view with a vote, chat and jukebox](../assets/screenshots/en/beamer.webp)

## Switching it on

1. On the server, tick **Big screen view (projector, TV)** in the LAN party section under **Settings → LAN server**; it applies at once. For a headless server use the server settings on the admin client.
2. Open the shown address (`http://<server>:28387/`) in the display's browser and switch it to full screen.

The language follows the browser; the setting **Language of the big screen view** or `?lang=en` in the address fixes it.

!!! warning "Open to the LAN"
    The page has no login. Everyone in the LAN can see the chat, nicknames, the schedule and the current song there. It is therefore off until you switch it on. Device ids, addresses and food orders are not served.

## What it shows

- At the top the server's name, whether food orders are open, and the server's time.
- In the middle, in turns (about every 15 seconds): schedule, games being played, tournaments, vote and ready check. Empty pages are left out; a new vote shows up at once and stays longer. A bar on the line above the footer shows when the next page comes; with only one page there is none.
- The chat on the right, the current song and the next requests at the bottom.
- New announcements fill the screen for 15 seconds.

## Music on the big screen

The bottom right shows the name of the screen, for example **Beamer 3fa2**. As an admin, choose it under **Play on** in the **Jukebox** tab. Only that screen gets the audio.

Browsers usually play sound only after a touch. Then **Turn sound on** appears: tap it once or press OK on the remote control. Volume and pause stay in the jukebox. Which formats play depends on the browser.

## Troubleshooting

- **Page not reachable:** the server's firewall has to allow incoming TCP `28387` (the installers set this up).
- **"Port 28387 is in use":** another program on the server uses the port.
- **Screen missing in the jukebox:** the page has to be open and visible; screens disappear about 10 seconds after closing.
