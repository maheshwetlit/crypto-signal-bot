# Manual close requests
The web tracker writes one JSON file here per request, e.g. `{"coin": "LIT", "source": "tracker", "requested_at": "..."}`.
The bot processes and deletes them on its next run (exit reason MANUAL).
