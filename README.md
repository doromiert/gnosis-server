# Gnosis server

WebRTC rendezvous and fallback WebSocket relay for Gnosis shared browsing.
The host approves each participant. Page events, input, cursors and WebRTC
signaling are encrypted by the clients; the invitation key is never sent here.
Rooms live in memory and end when the host disconnects. No page recordings,
account cookies, or invitation keys are stored on the server.

Run `nix run . -- --port 8766`. Put `/session` behind a TLS reverse proxy.
`nixosModules.default` adds `services.gnosis-server` and the
`/gnosis-session/` WebSocket route to an existing nginx virtual host.

If a separate public nginx proxy sits in front of that virtual host, forward
the coordinator prefix to the internal nginx as well. A catch-all proxy to
another application (for example Forgejo) will otherwise return 404:

```nginx
location /gnosis-session/ {
    proxy_pass http://INTERNAL_NGINX_ADDRESS;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 90s;
    proxy_send_timeout 90s;
    proxy_buffering off;
}
```

Keep `proxy_pass` without a URI suffix here: the internal module handles
stripping `/gnosis-session/`. Gnosis's server field takes
`wss://PUBLIC_HOST/gnosis-session` and appends `/session` itself.
Check `https://PUBLIC_HOST/gnosis-session/health` and an actual WebSocket
connection after validating and reloading nginx. See nginx's
[WebSocket proxy documentation](https://nginx.org/en/docs/http/websocket.html).

The server defaults to loopback. It is a rendezvous/relay, not an HTTP proxy or
a TURN server. Restricted networks fall back to the encrypted WebSocket route.

Protocol checks: `nix build .#checks.x86_64-linux.protocol`.

License: GPL-3.0-or-later.
