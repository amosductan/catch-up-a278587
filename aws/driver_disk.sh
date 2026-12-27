#!/bin/bash
# Runs on a fresh Amazon Linux 2023 box (as root, from EC2 user data). No credentials, no keys.
# Order: known answers n = 3..26 under two layouts (gate), the solver's test script (recorded), then n = 39 with catchup_layers_disk.py. Results are served
# read-only on port 8000 and echoed to the system log. Hard stop: the box powers off after CAP_MINUTES
# no matter what (launch it with "shutdown behavior = terminate" so power-off ends the bill).
CAP_MINUTES=${CAP_MINUTES:-360}
shutdown -h +$CAP_MINUTES
mkdir -p /work/results /work/scratch && cd /work
say() { echo "$(date -u +%FT%TZ) $*" | tee -a /work/results/status.txt > /dev/console; }
(cd /work/results && nohup python3 -m http.server 8000 > /dev/null 2>&1 &)
say "boot: $(nproc) cpus, $(free -g | awk '/Mem:/{print $2}') GiB, $(df -BG --output=avail /work | tail -1) free, cap ${CAP_MINUTES} min"
dnf install -y python3.11 python3.11-pip > /work/results/install.log 2>&1
python3.11 -m pip install numpy numba zstandard >> /work/results/install.log 2>&1
python3.11 -c "import numpy, numba, zstandard; print(numpy.__version__, numba.__version__, zstandard.__version__)" >> /work/results/status.txt 2>&1 || { say "FAIL install"; sleep ${FINAL_SLEEP:-1800}; shutdown -h now; exit 1; }
say "solver sha256 $(sha256sum catchup_layers_disk.py | cut -c1-64)"

SMALL="3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26"
python3.11 catchup_layers_disk.py $SMALL --scratch /work/scratch --top-bits 6 --low-bits 5 --workers 8 --compress zstd 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_a.txt
python3.11 catchup_layers_disk.py $SMALL --scratch /work/scratch --top-bits 13 --low-bits 13 --workers $(nproc) --compress zstd 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_b.txt
if cmp -s results/selftest_a.txt aws/expected_small.txt && cmp -s results/selftest_b.txt aws/expected_small.txt; then
  say "selftest PASS (n = 3..26, two layouts)"
else
  say "selftest FAIL"; sleep ${FINAL_SLEEP:-1800}; shutdown -h now; exit 1
fi
# The solver's own test script (stop/resume, damaged file). Recorded, not a gate: its kill timing was tuned on a laptop.
python3.11 catchup_layers_disk_test.py /work/scratch/test > results/selftest_disk.txt 2>&1
say "test script: $(tail -1 results/selftest_disk.txt | cut -c1-120)"

say "start disk n=39"
python3.11 catchup_layers_disk.py 39 --scratch /work/scratch --top-bits 13 --low-bits 13 --workers $(nproc) --compress zstd > results/disk_39.log 2>&1
say "disk $(grep '^n=' results/disk_39.log | cut -c1-200 || echo 'n=39 NO RESULT')"
grep -q '^n=39 ' results/disk_39.log && say "RESULT n=39" || say "NO RESULT n=39"
cat results/disk_39.log > /dev/console 2>/dev/null
say "ALL DONE; powering off in 45 minutes"
sleep ${FINAL_SLEEP:-2700}
shutdown -h now
