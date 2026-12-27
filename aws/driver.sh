#!/bin/bash
# Runs on a fresh Amazon Linux 2023 box (as root, from EC2 user data). No credentials, no keys.
# Order: self-test both solvers against known terms, then n = 35..38, each n by both solvers
# before the next. Results are served read-only on port 8000 and echoed to the system log.
# Hard stop: the box powers off after CAP_MINUTES no matter what (launch it with
# "shutdown behavior = terminate" so power-off ends the bill).
CAP_MINUTES=${CAP_MINUTES:-2340}
NS="${NS:-35 36 37 38}"
shutdown -h +$CAP_MINUTES
mkdir -p /work/results /work/scratch && cd /work
say() { echo "$(date -u +%FT%TZ) $*" | tee -a /work/results/status.txt > /dev/console; }
(cd /work/results && nohup python3 -m http.server 8000 > /dev/null 2>&1 &)
say "boot: $(nproc) cpus, $(free -g | awk '/Mem:/{print $2}') GiB, cap ${CAP_MINUTES} min"
dnf install -y python3.11 python3.11-pip > /work/results/install.log 2>&1
python3.11 -m pip install numpy numba >> /work/results/install.log 2>&1
python3.11 -c "import numpy, numba; print(numpy.__version__, numba.__version__)" >> /work/results/status.txt 2>&1 || { say "FAIL install"; sleep ${FINAL_SLEEP:-1800}; shutdown -h now; exit 1; }

SMALL="3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26"
python3.11 catchup_layers.py $SMALL --low-bits 12 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_main.txt
python3.11 catchup_layers_check.py $SMALL 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_check.txt
python3.11 catchup_layers.py 19 20 21 22 23 --wide --split 4 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_main_wide.txt
python3.11 catchup_layers_check.py 21 22 --wide --split 4 2>&1 | grep '^n=' | sed 's/ seconds.*//' > results/selftest_check_wide.txt
if cmp -s results/selftest_main.txt expected_small.txt && cmp -s results/selftest_check.txt expected_small.txt \
   && cmp -s results/selftest_main_wide.txt <(grep -E '^n=(19|20|21|22|23) ' expected_small.txt) \
   && cmp -s results/selftest_check_wide.txt <(grep -E '^n=(21|22) ' expected_small.txt); then
  say "selftest PASS"
else
  say "selftest FAIL"; sleep ${FINAL_SLEEP:-1800}; shutdown -h now; exit 1
fi

for n in $NS; do
  say "start main n=$n"
  python3.11 catchup_layers.py $n --scratch /work/scratch > results/main_$n.log 2>&1
  say "main $(grep '^n=' results/main_$n.log | cut -c1-90 || echo "n=$n NO RESULT")"
  say "start check n=$n"
  python3.11 catchup_layers_check.py $n --scratch /work/scratch > results/check_$n.log 2>&1
  say "check $(grep '^n=' results/check_$n.log | cut -c1-90 || echo "n=$n NO RESULT")"
  a=$(grep '^n=' results/main_$n.log | sed 's/ seconds.*//'); b=$(grep '^n=' results/check_$n.log | sed 's/ seconds.*//')
  if [ -n "$a" ] && [ "$a" = "$b" ]; then say "AGREE n=$n"; else say "DISAGREE n=$n"; fi
  cat results/main_$n.log results/check_$n.log > /dev/console 2>/dev/null
done
say "ALL DONE; powering off in 45 minutes"
sleep ${FINAL_SLEEP:-2700}
shutdown -h now
