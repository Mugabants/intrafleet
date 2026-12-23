# Keeps the server's private Traccar website open on this PC at http://127.0.0.1:8083, reconnecting if it drops.
# Setup (starts when you sign in to Windows): docs/DEPLOY.md.
param(
  [Parameter(Mandatory)] [string] $Server,
  [Parameter(Mandatory)] [string] $Key,
  [int] $Port = 8083
)
while ($true) {
  # -n: without a window, ssh would otherwise wait for keyboard input.
  ssh.exe -n -N -i $Key -L "127.0.0.1:${Port}:127.0.0.1:8082" -o BatchMode=yes -o ConnectTimeout=20 -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 $Server
  Start-Sleep -Seconds 10
}