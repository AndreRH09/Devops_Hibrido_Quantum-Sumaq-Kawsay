#!/usr/bin/env bash
# Despliega una versión, la verifica y restaura la anterior si falla.
# Uso: SITE_HOST=... IMAGE=... deploy.sh <commit>
set -euo pipefail
cd "$(dirname "$0")"

commit=${1:?falta el commit}
[[ $commit =~ ^[0-9a-f]{40}$ ]] || { echo "commit inválido" >&2; exit 2; }

mkdir -p state
exec 9>state/lock
flock -n 9 || { echo "ya hay un despliegue en curso" >&2; exit 3; }

: "${API_SECRET:=$(aws ssm get-parameter --name /qsk/api-secret --with-decryption --query Parameter.Value --output text)}"
# Opcionales: sin ellos el hardware queda bloqueado y el resto funciona igual
optional() { aws ssm get-parameter --name "$1" --with-decryption --query Parameter.Value --output text 2>/dev/null || true; }
: "${IBM_QUANTUM_API_KEY:=$(optional /qsk/ibm-api-key)}"
: "${IBM_QUANTUM_CRN:=$(optional /qsk/ibm-crn)}"
export API_SECRET SITE_HOST IMAGE IBM_QUANTUM_API_KEY IBM_QUANTUM_CRN
previous=$(cat state/current 2>/dev/null || true)

record() {
  printf '{"commit":"%s","at":"%s","status":"%s"}\n' "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$2" >> state/deployments.jsonl
}

# /health debe informar ese commit y un cálculo N=3 debe terminar en el óptimo
verify() {
  docker compose exec -T -e EXPECTED="$1" api python - <<'PY'
import json, os, time, urllib.request as u

headers = {"Authorization": "Bearer " + os.environ["API_SECRET"], "X-Role": "demo", "Content-Type": "application/json"}

def call(path, body=None):
    data = json.dumps(body).encode() if body else None
    return json.load(u.urlopen(u.Request("http://127.0.0.1:8000" + path, data, headers), timeout=10))

commit = call("/health")["commit"]
assert commit == os.environ["EXPECTED"], f"/health informa {commit}"
job = call("/jobs", {"instance": "n3", "method": "hybrid"})
end = time.monotonic() + 60
while job["status"] in ("queued", "running") and time.monotonic() < end:
    time.sleep(0.5)
    job = call("/jobs/" + job["id"])
assert job["status"] == "done" and job["result"]["cost"] == 24, f"N=3: {job['status']} {job['error']}"
print("verificado", commit[:7])
PY
}

release() {
  export TAG=$1
  docker compose up -d --wait --wait-timeout 90 && verify "$1"
}

if ! docker pull -q "$IMAGE:$commit"; then
  record "$commit" failed
  echo "no se pudo descargar la imagen; la versión activa no cambió" >&2
  exit 1
fi

if release "$commit"; then
  echo "$commit" > state/current
  record "$commit" active
  docker image prune -af --filter until=168h >/dev/null
  echo "desplegado ${commit:0:7}"
  exit 0
fi

TAG=$commit docker compose logs --tail 30 api >&2 || true
if [[ -n $previous && $previous != "$commit" ]] && release "$previous"; then
  record "$commit" rolled_back
  echo "revertido a ${previous:0:7}" >&2
else
  record "$commit" failed
  echo "falló y no hay versión anterior que restaurar" >&2
fi
exit 1
