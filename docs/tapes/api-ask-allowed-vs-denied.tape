# api-ask-allowed-vs-denied: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Needs the default stack up and seeded (make up && make seed) unless noted. Re-record: vhs docs/tapes/api-ask-allowed-vs-denied.tape
Source "docs/tapes/_settings.tape"
Set Height 520
Output docs/images/api-ask-allowed-vs-denied.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Hide
Type "make serve >/tmp/parity-serve.log 2>&1 & until curl -fs 127.0.0.1:8090/readyz >/dev/null; do sleep 1; done; clear" Enter
Wait
Show
Type "make api-smoke    # alice (allowed), gina (no groups), and no token" Enter
Wait
Sleep 3s
Screenshot docs/images/api-ask-allowed-vs-denied.png
Sleep 1500ms
Type "clear" Enter
Sleep 500ms
Type `curl -s 127.0.0.1:8090/metrics | grep -E '^parity_(asks|denials)_total|^parity_http_requests_total|^parity_query_seconds_(count|sum)'` Enter
Wait
Sleep 3s
Screenshot docs/images/prometheus-metrics.png
Sleep 1500ms
Hide
Type "kill %1 2>/dev/null; pkill -TERM -f 'parity serve'; clear" Enter
Sleep 2s
