#!/usr/bin/env bash
# Smoke test any deployment: ./smoke.sh http://localhost:8000
B=${1:-http://localhost:8000}; A=$(mktemp); C=$(mktemp)
j() { python3 -c "import sys,json;d=json.load(sys.stdin);print($1)"; }
echo "health:   $(curl -s $B/api/health)"
curl -s -c $A -H 'Content-Type: application/json' -d '{"email":"alice@ajaia.dev"}' $B/api/login >/dev/null
curl -s -c $C -H 'Content-Type: application/json' -d '{"email":"carol@ajaia.dev"}' $B/api/login >/dev/null
ID=$(curl -s -b $A -H 'Content-Type: application/json' -d '{"title":"Smoke test"}' $B/api/documents | j "d['document']['id']")
echo "created:  $ID"
echo "edit v1:  $(curl -s -o /dev/null -w '%{http_code}' -b $A -X PATCH -H 'Content-Type: application/json' -d '{"version":1,"content":"{\"ops\":[{\"insert\":\"hi\\n\"}]}"}' $B/api/documents/$ID) (expect 200)"
echo "stale v1: $(curl -s -o /dev/null -w '%{http_code}' -b $A -X PATCH -H 'Content-Type: application/json' -d '{"version":1,"title":"x"}' $B/api/documents/$ID) (expect 409)"
echo "carol before share: $(curl -s -o /dev/null -w '%{http_code}' -b $C $B/api/documents/$ID) (expect 404)"
curl -s -b $A -H 'Content-Type: application/json' -d '{"email":"carol@ajaia.dev","role":"viewer"}' $B/api/documents/$ID/shares >/dev/null
echo "carol after share:  $(curl -s -b $C $B/api/documents/$ID | j "d['document']['role']") (expect viewer)"
echo "carol edit:         $(curl -s -o /dev/null -w '%{http_code}' -b $C -X PATCH -H 'Content-Type: application/json' -d '{"version":2,"title":"x"}' $B/api/documents/$ID) (expect 403)"
printf '# Hello\n\n**bold**\n' > /tmp/smoke-$$.md
IMP=$(curl -s -b $A -F "file=@/tmp/smoke-$$.md" $B/api/documents/import | j "d['document']['id']")
echo "import md: $IMP (expect a doc id)"
curl -s -o /dev/null -b $A -X DELETE $B/api/documents/$IMP
echo "delete:   $(curl -s -o /dev/null -w '%{http_code}' -b $A -X DELETE $B/api/documents/$ID) (expect 204)"
rm -f $A $C /tmp/smoke-$$.md
