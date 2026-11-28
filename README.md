# Gnosis server

WebRTC rendezvous and fallback WebSocket relay for Gnosis shared browsing.
The host approves each participant. Page events, input, cursors and WebRTC
signaling are encrypted by the clients; the invitation key is never sent here.
Rooms live in memory and end when the host disconnects. No page recordings,
account cookies, or invitation keys are stored on the server.

Run `nix run . -- --port 8766`. Put `/session` behind a TLS reverse proxy.
`nixosModules.default` adds `services.gnosis-server` and the
`/gnosis-session/` WebSocket route to an existing nginx virtual host.

The server defaults to loopback. It is a rendezvous/relay, not an HTTP proxy or
a TURN server. Restricted networks fall back to the encrypted WebSocket route.

Protocol checks: `nix build .#checks.x86_64-linux.protocol`.

License: GPL-3.0-or-later.
