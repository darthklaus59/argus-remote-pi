`UWI-WEBSOCKET-FIX.md`

```markdown
# Dynamic WebSocket Host for UUGear Web Interface (UWI)

## Problem & Root Cause
In `/opt/uwi`, the web interface is served via `uwi.sh` and `websocketd`. Originally, `/opt/uwi/uwi.conf` contained a hardcoded IP address (`192.168.50.1`):

```text
host='192.168.50.1';
port=8000;
web_socket_url='ws://'+host+':'+port+'/';

```

When `host='0.0.0.0'` is configured instead, `websocketd` binds to all network interfaces, while the browser still attempts to open a WebSocket connection to `ws://0.0.0.0:8000/`. That fails because `0.0.0.0` is a server bind address rather than a valid target address for a browser client.

In addition, `uwi.conf` is evaluated by both Bash and JavaScript, so putting complex expressions or `window` checks directly inside `uwi.conf` can cause script or syntax errors.

## Goal

Ensure the web UI and its WebSocket connection work regardless of how the host is accessed:

* Local access (`localhost` or a locally attached display)
* Direct Ethernet / LAN connection
* Wi-Fi connection

## Changes

### 1. Create Backups

Back up the files before editing:

```bash
cp /opt/uwi/uwi.conf /opt/uwi/uwi.conf.bak
cp /opt/uwi/common/js/common.js /opt/uwi/common/js/common.js.bak

```

### 2. Keep `/opt/uwi/uwi.conf` Simple and Dual-Compatible

Keep only straightforward assignments in `/opt/uwi/uwi.conf` that parse cleanly in both Bash and JavaScript:

```text
host='0.0.0.0';
port=8000;

```

*(Note: If your Witty Pi software is installed in a custom directory such as `/opt/wtp` or `/opt/wittypi`, make sure `wittypi3` / `wittypi4` in `uwi.conf` points to the actual installation path.)*

### 3. Build `web_socket_url` Dynamically in `/opt/uwi/common/js/common.js`

In `/opt/uwi/common/js/common.js` (right before `new WebSocket(web_socket_url)` is instantiated), derive the host, protocol, and port dynamically from the current browser location:

```javascript
const wsHost = window.location.hostname || 'localhost';
const wsPort = (typeof port !== 'undefined') ? port : 8000;
const wsProtocol = (window.location.protocol === 'https:') ? 'wss:' : 'ws:';
const web_socket_url = wsProtocol + '//' + wsHost + ':' + wsPort + '/';

```

### 4. Restart the Service and Bypass Browser Cache

Restart the running `websocketd` process and start `/opt/uwi/uwi.sh` again:

```bash
pkill -f "/opt/uwi/websocketd"
/opt/uwi/uwi.sh &

```

Then reload the page in the browser with `Ctrl + F5` so stale scripts are not served from cache.

## Verification

1. **Process check:** `ps aux | grep -E "uwi|websocketd"` confirms `websocketd` is running on port `8000`.
2. **Browser console (`F12`):** No syntax or WebSocket connection errors appear when loading the UI.
3. **Access paths:** Accessing the UI via `localhost`, LAN IP, or Wi-Fi IP loads the page and establishes a working WebSocket connection.

```

```
